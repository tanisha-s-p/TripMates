import os
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy import func, or_, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from models import (
    db,
    Activity,
    Destination,
    Student,
    Trip,
    TripCategory,
    TripParticipant,
    University,
)

load_dotenv(Path(__file__).resolve().parent / ".env")

# The built React app (client/dist). In the cloud, Flask serves it, so the
# page and the API share one URL. Locally, Vite's dev server is used instead.
CLIENT_DIST = Path(__file__).resolve().parent.parent / "client" / "dist"

app = Flask(__name__, static_folder=None)

# On Google Cloud Run, INSTANCE_CONNECTION_NAME is set and the app reaches
# Cloud SQL through a Unix socket that Cloud Run mounts at /cloudsql/<name>.
# The database has no public network access. Locally, host and port are used.
instance_connection_name = os.getenv("INSTANCE_CONNECTION_NAME")
if instance_connection_name:
    db_location = {
        "query": {
            "unix_socket": f"/cloudsql/{instance_connection_name}",
            "charset": "utf8mb4",
        }
    }
else:
    db_location = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "query": {"charset": "utf8mb4"},
    }

app.config["SQLALCHEMY_DATABASE_URI"] = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME"),
    **db_location,
)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    # Isolation level for every transaction (see README, Transactions).
    # REPEATABLE READ is InnoDB's default; it is set here explicitly.
    # - Reads (e.g. the report) see one consistent snapshot for the whole
    #   transaction, so the trip list and its statistics always agree.
    # - Writes that check capacity or dates do NOT rely on the snapshot: they
    #   use locking reads (SELECT ... FOR UPDATE / FOR SHARE), which read the
    #   latest committed rows and lock them until commit or rollback.
    "isolation_level": "REPEATABLE READ",
    # Check pooled connections before use and replace old ones, because a
    # cloud database can close idle connections.
    "pool_pre_ping": True,
    "pool_recycle": 280,
}
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# SQL_ECHO=1 prints every SQL statement and, separately, its bound parameter
# values. Used in the demo to show that user input never becomes SQL text.
app.config["SQLALCHEMY_ECHO"] = os.getenv("SQL_ECHO") == "1"

# Only the local Vite dev server needs CORS. In the cloud the page and the
# API come from the same origin.
CORS(
    app,
    resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173"]}},
)
db.init_app(app)


# ---------- Counts: participants and activities per trip ----------

def load_trip_counts(trip_ids):
    """Return {trip_id: counts} using two grouped queries for all trips at once."""
    counts = {
        trip_id: {
            "spots_taken": 0,
            "waitlisted": 0,
            "participant_total": 0,
            "activity_count": 0,
        }
        for trip_id in trip_ids
    }
    if not trip_ids:
        return counts

    participant_rows = db.session.execute(
        select(TripParticipant.trip_id, TripParticipant.status, func.count())
        .where(TripParticipant.trip_id.in_(trip_ids))
        .group_by(TripParticipant.trip_id, TripParticipant.status)
    ).all()
    for trip_id, status, number in participant_rows:
        counts[trip_id]["participant_total"] += number
        if status == "confirmed":
            counts[trip_id]["spots_taken"] = number
        elif status == "waitlisted":
            counts[trip_id]["waitlisted"] = number

    activity_rows = db.session.execute(
        select(Activity.trip_id, func.count())
        .where(Activity.trip_id.in_(trip_ids))
        .group_by(Activity.trip_id)
    ).all()
    for trip_id, number in activity_rows:
        counts[trip_id]["activity_count"] = number

    return counts


# ---------- Capacity helpers (used inside write transactions) ----------
#
# Concurrency design:
# Each write endpoint is one transaction: Flask-SQLAlchemy starts it at the
# first query, and the endpoint ends it with commit() on success or rollback()
# on any validation error or database error, so no partial change is saved.
#
# The race to prevent: two students take the last spot at the same time.
# Under plain REPEATABLE READ both requests could count "3 of 4 confirmed"
# from their snapshots and both insert as confirmed (5 of 4). So every write
# that depends on a trip's participants or dates first locks that trip's row
# with SELECT ... FOR UPDATE. A second request for the same trip waits at that
# line until the first commits, then reads the new count. Requests for
# different trips lock different rows and do not wait for each other.
# SERIALIZABLE is not needed: it would add shared locks to every plain read
# (including reports), causing more waiting and deadlocks for no extra safety.

PARTICIPANT_STATUSES = ("confirmed", "waitlisted", "cancelled")


def lock_trip(trip_id):
    """SELECT ... FOR UPDATE on one trip row.

    Every write that changes a trip's participants locks the trip row first,
    so two requests for the same trip run one after the other, not interleaved.
    The lock is released at commit or rollback.
    """
    return db.session.scalars(
        select(Trip)
        .where(Trip.trip_id == trip_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def count_confirmed(trip_id):
    """Number of confirmed participants on a trip.

    Uses a locking read (FOR SHARE) so it sees the latest committed rows,
    not an older REPEATABLE READ snapshot.
    """
    return db.session.scalar(
        select(func.count())
        .select_from(TripParticipant)
        .where(
            TripParticipant.trip_id == trip_id,
            TripParticipant.status == "confirmed",
        )
        .with_for_update(read=True)
    )


def promote_from_waitlist(trip):
    """Confirm the earliest waitlisted students while free spots remain.

    Runs in the caller's transaction, so it commits or rolls back with it.
    Returns the names of the promoted students.
    """
    free_spots = trip.max_participants - count_confirmed(trip.trip_id)
    if free_spots <= 0:
        return []

    waiting = db.session.scalars(
        select(TripParticipant)
        .where(
            TripParticipant.trip_id == trip.trip_id,
            TripParticipant.status == "waitlisted",
        )
        .order_by(TripParticipant.joined_at, TripParticipant.student_id)
        .limit(free_spots)
        .with_for_update()
    ).all()
    for participant in waiting:
        participant.status = "confirmed"
    return [participant.student.name for participant in waiting]


def error_response(message, status_code, fields=None):
    """Roll back (releasing any row locks) and return a JSON error."""
    db.session.rollback()
    body = {"error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status_code


# ---------- Serialisers: turn model objects into JSON-friendly dicts ----------

def trip_to_dict(trip, counts):
    return {
        "trip_id": trip.trip_id,
        "title": trip.title,
        "organiser": {
            "student_id": trip.organiser.student_id,
            "name": trip.organiser.name,
        },
        "destination": {
            "destination_id": trip.destination.destination_id,
            "city": trip.destination.city,
            "country": trip.destination.country,
        },
        "category": {
            "category_id": trip.category.category_id,
            "category_name": trip.category.category_name,
        },
        "departure_date": trip.departure_date.isoformat(),
        "return_date": trip.return_date.isoformat(),
        "budget_per_person": float(trip.budget_per_person),
        "max_participants": trip.max_participants,
        "spots_taken": counts["spots_taken"],
        "waitlisted": counts["waitlisted"],
        "participant_total": counts["participant_total"],
        "activity_count": counts["activity_count"],
    }


def trips_to_json(trips):
    """Serialise a list of trips, adding participant and activity counts."""
    counts = load_trip_counts([trip.trip_id for trip in trips])
    return [trip_to_dict(trip, counts[trip.trip_id]) for trip in trips]


def trip_query():
    """Base query that loads each trip with its related rows in one go."""
    return select(Trip).options(
        joinedload(Trip.organiser),
        joinedload(Trip.destination),
        joinedload(Trip.category),
    )


# ---------- Validation helpers ----------
#
# SQL injection protection:
# 1. Every query is built with SQLAlchemy (select(), .where(), ORM objects),
#    never by joining strings. SQLAlchemy produces SQL with %(name)s
#    placeholders and passes the values separately as bound parameters.
#    The driver (PyMySQL) escapes and quotes each value as a literal before
#    it is sent, so input is always data and can never change the SQL.
#    Run with SQL_ECHO=1 to see the placeholders and the values in the log.
# 2. The only raw SQL is text("SELECT DATABASE(), VERSION()") in /api/health,
#    a constant with no user input.
# 3. Input is also validated and converted to the right type before it reaches
#    a query (the helpers below, and <int:...> in the routes), so a value like
#    "1 OR 1=1" is rejected with a 400 error.

def parse_int(value):
    """Return an int, or None if the value is not a whole number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def parse_date(value):
    """Return a date from a YYYY-MM-DD string, or None if invalid."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def parse_money(value):
    """Return a Decimal rounded to 2 places, or None if invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value).strip())
        if not amount.is_finite():
            return None
        return amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def validate_trip_payload(data):
    """Check a trip payload. Returns (clean_values, errors)."""
    clean = {}
    errors = {}

    # Title
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        errors["title"] = "Title is required."
    elif len(title.strip()) > 150:
        errors["title"] = "Title must be 150 characters or fewer."
    else:
        clean["title"] = title.strip()

    # Foreign keys: the referenced row must exist
    for field, model, label in [
        ("organiser_id", Student, "organiser"),
        ("destination_id", Destination, "destination"),
        ("category_id", TripCategory, "category"),
    ]:
        value = parse_int(data.get(field))
        if value is None:
            errors[field] = f"Please select a {label}."
        elif db.session.get(model, value) is None:
            errors[field] = f"The selected {label} does not exist."
        else:
            clean[field] = value

    # Dates
    departure = parse_date(data.get("departure_date"))
    returning = parse_date(data.get("return_date"))
    if departure is None:
        errors["departure_date"] = "A valid departure date (YYYY-MM-DD) is required."
    else:
        clean["departure_date"] = departure
    if returning is None:
        errors["return_date"] = "A valid return date (YYYY-MM-DD) is required."
    else:
        clean["return_date"] = returning
    if departure and returning and returning < departure:
        errors["return_date"] = "Return date cannot be before the departure date."
        clean.pop("return_date", None)

    # Budget
    budget = parse_money(data.get("budget_per_person"))
    if budget is None:
        errors["budget_per_person"] = "Budget per person must be a number."
    elif budget < 0:
        errors["budget_per_person"] = "Budget per person cannot be negative."
    elif budget > Decimal("99999999.99"):
        errors["budget_per_person"] = "Budget per person is too large."
    else:
        clean["budget_per_person"] = budget

    # Maximum participants
    max_participants = parse_int(data.get("max_participants"))
    if max_participants is None:
        errors["max_participants"] = "Maximum participants must be a whole number."
    elif max_participants <= 0:
        errors["max_participants"] = "Maximum participants must be at least 1."
    elif max_participants > 2147483647:
        errors["max_participants"] = "Maximum participants is too large."
    else:
        clean["max_participants"] = max_participants

    return clean, errors


def validate_activity_payload(data, trip):
    """Check an activity payload against its trip. Returns (clean_values, errors)."""
    clean = {}
    errors = {}

    name = data.get("activity_name")
    if not isinstance(name, str) or not name.strip():
        errors["activity_name"] = "Activity name is required."
    elif len(name.strip()) > 150:
        errors["activity_name"] = "Activity name must be 150 characters or fewer."
    else:
        clean["activity_name"] = name.strip()

    # The activity must happen during the trip (both ends inclusive).
    activity_date = parse_date(data.get("activity_date"))
    if activity_date is None:
        errors["activity_date"] = "A valid date (YYYY-MM-DD) is required."
    elif not trip.departure_date <= activity_date <= trip.return_date:
        errors["activity_date"] = (
            f"Date must be between {trip.departure_date.isoformat()} "
            f"and {trip.return_date.isoformat()} (the trip dates)."
        )
    else:
        clean["activity_date"] = activity_date

    cost = parse_money(data.get("estimated_cost"))
    if cost is None:
        errors["estimated_cost"] = "Estimated cost must be a number."
    elif cost < 0:
        errors["estimated_cost"] = "Estimated cost cannot be negative."
    elif cost > Decimal("99999999.99"):
        errors["estimated_cost"] = "Estimated cost is too large."
    else:
        clean["estimated_cost"] = cost

    return clean, errors


def activity_to_dict(activity):
    return {
        "activity_id": activity.activity_id,
        "activity_name": activity.activity_name,
        "activity_date": activity.activity_date.isoformat(),
        "estimated_cost": float(activity.estimated_cost),
    }


# ---------- Health check ----------

@app.route("/api/health")
def health():
    try:
        row = db.session.execute(text("SELECT DATABASE(), VERSION()")).one()
        return jsonify({"status": "ok", "database": row[0], "mysql_version": row[1]})
    except Exception as error:
        print("Database connection error:", error)
        return jsonify({"status": "error", "message": "Database connection failed"}), 500


# ---------- Trips: read ----------

@app.route("/api/trips", methods=["GET"])
def get_trips():
    trips = db.session.scalars(
        trip_query().order_by(Trip.departure_date, Trip.trip_id)
    ).all()
    return jsonify(trips_to_json(trips))


@app.route("/api/trips/<int:trip_id>", methods=["GET"])
def get_trip(trip_id):
    trip = db.session.scalars(
        trip_query().where(Trip.trip_id == trip_id)
    ).first()
    if trip is None:
        return jsonify({"error": f"Trip {trip_id} not found"}), 404
    return jsonify(trips_to_json([trip])[0])


@app.route("/api/trips/<int:trip_id>/details", methods=["GET"])
def get_trip_details(trip_id):
    """One trip plus its participants, activities, and total activity cost."""
    trip = db.session.scalars(
        trip_query().where(Trip.trip_id == trip_id)
    ).first()
    if trip is None:
        return jsonify({"error": f"Trip {trip_id} not found"}), 404

    # Participants joined to their student and university rows
    participant_rows = db.session.execute(
        select(
            Student.student_id,
            Student.name,
            University.name,
            TripParticipant.status,
            TripParticipant.joined_at,
        )
        .join(Student, Student.student_id == TripParticipant.student_id)
        .join(University, University.university_id == Student.university_id)
        .where(TripParticipant.trip_id == trip_id)
        .order_by(TripParticipant.joined_at, Student.name)
    ).all()

    activities = db.session.scalars(
        select(Activity)
        .where(Activity.trip_id == trip_id)
        .order_by(Activity.activity_date, Activity.activity_id)
    ).all()

    # Total calculated by MySQL; COALESCE turns "no activities" into 0
    total_activity_cost = db.session.scalar(
        select(func.coalesce(func.sum(Activity.estimated_cost), 0))
        .where(Activity.trip_id == trip_id)
    )

    details = trips_to_json([trip])[0]
    details["participants"] = [
        {
            "student_id": student_id,
            "name": name,
            "university": university,
            "status": status,
            "joined_at": joined_at.isoformat(),
        }
        for student_id, name, university, status, joined_at in participant_rows
    ]
    details["activities"] = [activity_to_dict(a) for a in activities]
    details["total_activity_cost"] = float(total_activity_cost)
    # Negative means the activities cost more than the budget per person.
    details["budget_remaining"] = float(trip.budget_per_person - total_activity_cost)
    return jsonify(details)


# ---------- Trips: create, update, delete ----------

@app.route("/api/trips", methods=["POST"])
def create_trip():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    clean, errors = validate_trip_payload(data)
    if errors:
        return jsonify({"error": "Validation failed", "fields": errors}), 400

    try:
        trip = Trip(**clean)
        db.session.add(trip)
        db.session.commit()
        new_id = trip.trip_id
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Create trip failed:", error)
        return jsonify({"error": "Could not save the trip."}), 500

    created = db.session.scalars(trip_query().where(Trip.trip_id == new_id)).first()
    return jsonify(trips_to_json([created])[0]), 201


@app.route("/api/trips/<int:trip_id>", methods=["PUT"])
def update_trip(trip_id):
    trip = db.session.get(Trip, trip_id)
    if trip is None:
        return jsonify({"error": f"Trip {trip_id} not found"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    clean, errors = validate_trip_payload(data)
    if errors:
        return jsonify({"error": "Validation failed", "fields": errors}), 400

    try:
        # Lock the trip so participants cannot be added while we check capacity.
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)

        confirmed = count_confirmed(trip_id)
        if clean["max_participants"] < confirmed:
            return error_response(
                "Validation failed",
                400,
                {
                    "max_participants": (
                        f"{confirmed} participants are already confirmed, "
                        f"so the maximum cannot be lower than {confirmed}."
                    )
                },
            )

        # New dates must still contain every activity of this trip.
        # Locking read (FOR SHARE) so it sees the latest committed activities.
        outside = db.session.scalars(
            select(Activity)
            .where(
                Activity.trip_id == trip_id,
                or_(
                    Activity.activity_date < clean["departure_date"],
                    Activity.activity_date > clean["return_date"],
                ),
            )
            .order_by(Activity.activity_date)
            .with_for_update(read=True)
        ).all()
        if outside:
            date_errors = {}
            for field, too_early in (("departure_date", True), ("return_date", False)):
                names = [
                    f'"{a.activity_name}" ({a.activity_date.isoformat()})'
                    for a in outside
                    if (a.activity_date < clean["departure_date"]) == too_early
                ]
                if names:
                    date_errors[field] = (
                        f"Activity {', '.join(names)} would fall outside the trip. "
                        "Move or delete it first."
                    )
            return error_response("Validation failed", 400, date_errors)

        for field, value in clean.items():
            setattr(trip, field, value)
        # If the maximum went up, waitlisted students fill the new spots.
        promote_from_waitlist(trip)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Update trip failed:", error)
        return jsonify({"error": "Could not update the trip."}), 500

    updated = db.session.scalars(trip_query().where(Trip.trip_id == trip_id)).first()
    return jsonify(trips_to_json([updated])[0])


@app.route("/api/trips/<int:trip_id>", methods=["DELETE"])
def delete_trip(trip_id):
    trip = db.session.get(Trip, trip_id)
    if trip is None:
        return jsonify({"error": f"Trip {trip_id} not found"}), 404

    try:
        # MySQL's ON DELETE CASCADE removes this trip's participants and activities.
        db.session.delete(trip)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Delete trip failed:", error)
        return jsonify({"error": "Could not delete the trip."}), 500

    return jsonify({"message": f"Trip {trip_id} deleted"})


# ---------- Participants: who is going on a trip ----------

def promoted_note(names):
    if not names:
        return ""
    return f" {', '.join(names)} moved from the waitlist to confirmed."


@app.route("/api/trips/<int:trip_id>/eligible-students", methods=["GET"])
def get_eligible_students(trip_id):
    """Students who can be added: not the organiser and not already on the trip."""
    trip = db.session.get(Trip, trip_id)
    if trip is None:
        return jsonify({"error": f"Trip {trip_id} not found"}), 404

    already_on_trip = (
        select(TripParticipant.student_id)
        .where(
            TripParticipant.trip_id == trip_id,
            TripParticipant.student_id == Student.student_id,
        )
        .exists()
    )
    students = db.session.scalars(
        select(Student)
        .where(Student.student_id != trip.organiser_id, ~already_on_trip)
        .order_by(Student.name)
    ).all()
    return jsonify(
        [{"student_id": s.student_id, "name": s.name} for s in students]
    )


@app.route("/api/trips/<int:trip_id>/participants", methods=["POST"])
def add_participant(trip_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400
    student_id = parse_int(data.get("student_id"))
    if student_id is None:
        return jsonify(
            {"error": "Validation failed", "fields": {"student_id": "Please select a student."}}
        ), 400

    try:
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)

        student = db.session.get(Student, student_id)
        if student is None:
            return error_response(
                "Validation failed", 400,
                {"student_id": "The selected student does not exist."},
            )
        if student_id == trip.organiser_id:
            return error_response("The organiser cannot join their own trip.", 409)
        existing = db.session.get(TripParticipant, (trip_id, student_id))
        if existing is not None:
            return error_response(
                f"{student.name} is already on this trip ({existing.status}).", 409
            )

        # Capacity check: safe because the trip row is locked.
        is_full = count_confirmed(trip_id) >= trip.max_participants
        status = "waitlisted" if is_full else "confirmed"
        db.session.add(
            TripParticipant(trip_id=trip_id, student_id=student_id, status=status)
        )
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Add participant failed:", error)
        return jsonify({"error": "Could not add the participant."}), 500

    if is_full:
        message = f"{student.name} was added to the waitlist because the trip is full."
    else:
        message = f"{student.name} was added as confirmed."
    return jsonify({"message": message, "status": status}), 201


@app.route(
    "/api/trips/<int:trip_id>/participants/<int:student_id>", methods=["PUT"]
)
def update_participant(trip_id, student_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400
    new_status = data.get("status")
    if new_status not in PARTICIPANT_STATUSES:
        return jsonify(
            {"error": "Validation failed",
             "fields": {"status": "Status must be confirmed, waitlisted or cancelled."}}
        ), 400

    try:
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)
        participant = db.session.get(TripParticipant, (trip_id, student_id))
        if participant is None:
            return error_response(f"Student {student_id} is not on this trip.", 404)

        name = participant.student.name
        old_status = participant.status
        if new_status == old_status:
            db.session.rollback()
            return jsonify({"message": f"{name} is already {old_status}."})

        confirmed = count_confirmed(trip_id)
        if new_status == "confirmed" and confirmed >= trip.max_participants:
            return error_response(
                f"Trip is full ({confirmed} of {trip.max_participants} spots taken).",
                409,
            )
        # The waitlist is only for full trips. Confirmed students do not count
        # themselves, so a confirmed student cannot be moved to the waitlist
        # while that would leave a spot free.
        others_confirmed = confirmed - (1 if old_status == "confirmed" else 0)
        if new_status == "waitlisted" and others_confirmed < trip.max_participants:
            return error_response(
                "The trip has free spots, so this student can be confirmed instead.",
                409,
            )

        participant.status = new_status
        promoted = promote_from_waitlist(trip) if old_status == "confirmed" else []
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Update participant failed:", error)
        return jsonify({"error": "Could not update the participant."}), 500

    return jsonify(
        {"message": f"{name} is now {new_status}." + promoted_note(promoted)}
    )


@app.route(
    "/api/trips/<int:trip_id>/participants/<int:student_id>", methods=["DELETE"]
)
def remove_participant(trip_id, student_id):
    try:
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)
        participant = db.session.get(TripParticipant, (trip_id, student_id))
        if participant is None:
            return error_response(f"Student {student_id} is not on this trip.", 404)

        name = participant.student.name
        was_confirmed = participant.status == "confirmed"
        db.session.delete(participant)
        # Delete and promotion commit together, or neither happens.
        promoted = promote_from_waitlist(trip) if was_confirmed else []
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Remove participant failed:", error)
        return jsonify({"error": "Could not remove the participant."}), 500

    return jsonify(
        {"message": f"{name} was removed from the trip." + promoted_note(promoted)}
    )


# ---------- Activities: what happens on a trip ----------

@app.route("/api/trips/<int:trip_id>/activities", methods=["POST"])
def add_activity(trip_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        # Lock the trip so its dates cannot change while we check this activity.
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)

        clean, errors = validate_activity_payload(data, trip)
        if errors:
            return error_response("Validation failed", 400, errors)

        activity = Activity(trip_id=trip_id, **clean)
        db.session.add(activity)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Add activity failed:", error)
        return jsonify({"error": "Could not save the activity."}), 500

    return jsonify(
        {
            "message": f'"{activity.activity_name}" was added.',
            "activity": activity_to_dict(activity),
        }
    ), 201


@app.route(
    "/api/trips/<int:trip_id>/activities/<int:activity_id>", methods=["PUT"]
)
def update_activity(trip_id, activity_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)
        activity = db.session.get(Activity, activity_id)
        if activity is None or activity.trip_id != trip_id:
            return error_response(f"Activity {activity_id} is not on this trip.", 404)

        clean, errors = validate_activity_payload(data, trip)
        if errors:
            return error_response("Validation failed", 400, errors)

        for field, value in clean.items():
            setattr(activity, field, value)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Update activity failed:", error)
        return jsonify({"error": "Could not update the activity."}), 500

    return jsonify(
        {
            "message": f'"{activity.activity_name}" was updated.',
            "activity": activity_to_dict(activity),
        }
    )


@app.route(
    "/api/trips/<int:trip_id>/activities/<int:activity_id>", methods=["DELETE"]
)
def delete_activity(trip_id, activity_id):
    try:
        trip = lock_trip(trip_id)
        if trip is None:
            return error_response(f"Trip {trip_id} not found", 404)
        activity = db.session.get(Activity, activity_id)
        if activity is None or activity.trip_id != trip_id:
            return error_response(f"Activity {activity_id} is not on this trip.", 404)

        name = activity.activity_name
        db.session.delete(activity)
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        print("Delete activity failed:", error)
        return jsonify({"error": "Could not delete the activity."}), 500

    return jsonify({"message": f'"{name}" was deleted.'})


# ---------- Report: filtered trips plus statistics ----------

@app.route("/api/reports/trips", methods=["GET"])
def trips_report():
    errors = {}
    filters = []

    # Departure date range (both ends optional)
    start_date = end_date = None
    start_raw = request.args.get("start_date", "").strip()
    end_raw = request.args.get("end_date", "").strip()

    if start_raw:
        start_date = parse_date(start_raw)
        if start_date is None:
            errors["start_date"] = "Start date must be in YYYY-MM-DD format."
        else:
            filters.append(Trip.departure_date >= start_date)

    if end_raw:
        end_date = parse_date(end_raw)
        if end_date is None:
            errors["end_date"] = "End date must be in YYYY-MM-DD format."
        else:
            filters.append(Trip.departure_date <= end_date)

    if start_date and end_date and start_date > end_date:
        errors["end_date"] = "End date cannot be before the start date."

    # Destination and category (both optional)
    destination_raw = request.args.get("destination_id", "").strip()
    if destination_raw:
        destination_id = parse_int(destination_raw)
        if destination_id is None:
            errors["destination_id"] = "Destination must be a valid ID."
        else:
            filters.append(Trip.destination_id == destination_id)

    category_raw = request.args.get("category_id", "").strip()
    if category_raw:
        category_id = parse_int(category_raw)
        if category_id is None:
            errors["category_id"] = "Category must be a valid ID."
        else:
            filters.append(Trip.category_id == category_id)

    # Budget per person range (both ends optional, inclusive)
    budget_limits = {}
    for key, label, compare in [
        ("min_budget", "Minimum budget", lambda amount: Trip.budget_per_person >= amount),
        ("max_budget", "Maximum budget", lambda amount: Trip.budget_per_person <= amount),
    ]:
        raw = request.args.get(key, "").strip()
        if not raw:
            continue
        amount = parse_money(raw)
        if amount is None:
            errors[key] = f"{label} must be a number."
        elif amount < 0:
            errors[key] = f"{label} cannot be negative."
        else:
            budget_limits[key] = amount
            filters.append(compare(amount))
    if (
        "min_budget" in budget_limits
        and "max_budget" in budget_limits
        and budget_limits["min_budget"] > budget_limits["max_budget"]
    ):
        errors["max_budget"] = "Maximum budget cannot be lower than the minimum."

    # Confirmed participants of each trip, as a correlated subquery:
    # (SELECT COUNT(*) FROM tripparticipants
    #  WHERE trip_id = trips.trip_id AND status = 'confirmed')
    confirmed_count = (
        select(func.count())
        .select_from(TripParticipant)
        .where(
            TripParticipant.trip_id == Trip.trip_id,
            TripParticipant.status == "confirmed",
        )
        .correlate(Trip)
        .scalar_subquery()
    )

    # Only trips that still have free spots (optional checkbox)
    available_raw = request.args.get("only_available", "").strip().lower()
    if available_raw not in ("", "0", "1", "false", "true"):
        errors["only_available"] = "only_available must be 1 or 0."
    elif available_raw in ("1", "true"):
        filters.append(confirmed_count < Trip.max_participants)

    if errors:
        return jsonify({"error": "Invalid filters", "fields": errors}), 400

    # Matching trips
    trips_select = trip_query()
    for condition in filters:
        trips_select = trips_select.where(condition)
    trips = db.session.scalars(
        trips_select.order_by(Trip.departure_date, Trip.trip_id)
    ).all()

    # Statistics, calculated by MySQL over the same filters
    stats_select = select(
        func.count(Trip.trip_id),
        func.avg(Trip.budget_per_person),
        func.count(func.distinct(Trip.destination_id)),
        func.avg(func.datediff(Trip.return_date, Trip.departure_date) + 1),
        # Fill rate of each trip as a percentage, averaged over the trips
        func.avg(confirmed_count * 100 / Trip.max_participants),
        func.coalesce(func.sum(confirmed_count), 0),
    )
    for condition in filters:
        stats_select = stats_select.where(condition)
    (
        trip_count,
        avg_budget,
        distinct_destinations,
        avg_length,
        avg_fill_rate,
        confirmed_travellers,
    ) = db.session.execute(stats_select).one()

    return jsonify(
        {
            "filters": {
                "start_date": start_raw or None,
                "end_date": end_raw or None,
                "destination_id": destination_raw or None,
                "category_id": category_raw or None,
                "min_budget": request.args.get("min_budget", "").strip() or None,
                "max_budget": request.args.get("max_budget", "").strip() or None,
                "only_available": available_raw in ("1", "true"),
            },
            "statistics": {
                "trip_count": trip_count,
                "average_budget_per_person": (
                    float(round(avg_budget, 2)) if avg_budget is not None else None
                ),
                "distinct_destinations": distinct_destinations,
                "average_trip_length_days": (
                    float(round(avg_length, 2)) if avg_length is not None else None
                ),
                "average_fill_rate_percent": (
                    float(round(avg_fill_rate, 1)) if avg_fill_rate is not None else None
                ),
                "confirmed_travellers": int(confirmed_travellers),
            },
            "trips": trips_to_json(trips),
        }
    )


# ---------- Lookup lists (these build the dropdowns in the UI) ----------

@app.route("/api/destinations", methods=["GET"])
def get_destinations():
    destinations = db.session.scalars(
        select(Destination).order_by(Destination.country, Destination.city)
    ).all()
    return jsonify(
        [
            {
                "destination_id": d.destination_id,
                "city": d.city,
                "country": d.country,
            }
            for d in destinations
        ]
    )


@app.route("/api/categories", methods=["GET"])
def get_categories():
    categories = db.session.scalars(
        select(TripCategory).order_by(TripCategory.category_name)
    ).all()
    return jsonify(
        [
            {"category_id": c.category_id, "category_name": c.category_name}
            for c in categories
        ]
    )


@app.route("/api/students", methods=["GET"])
def get_students():
    students = db.session.scalars(select(Student).order_by(Student.name)).all()
    return jsonify(
        [{"student_id": s.student_id, "name": s.name} for s in students]
    )


# ---------- Serve the built React app (cloud deployment) ----------

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_client(path):
    """Serve a file from client/dist, or index.html for any other page path."""
    if path.startswith("api/"):
        return jsonify({"error": "Not found"}), 404
    if not CLIENT_DIST.is_dir():
        return jsonify({"error": "Frontend not built. Run npm run build in client/."}), 404
    if path and (CLIENT_DIST / path).is_file():
        return send_from_directory(CLIENT_DIST, path)
    return send_from_directory(CLIENT_DIST, "index.html")


if __name__ == "__main__":
    app.run(port=5001, debug=True)