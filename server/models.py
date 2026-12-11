from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class University(db.Model):
    __tablename__ = "universities"

    university_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    country = db.Column(db.String(100), nullable=False)

    students = db.relationship("Student", back_populates="university")


class Student(db.Model):
    __tablename__ = "students"

    student_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True)
    university_id = db.Column(
        db.Integer, db.ForeignKey("universities.university_id"), nullable=False
    )

    university = db.relationship("University", back_populates="students")
    organised_trips = db.relationship("Trip", back_populates="organiser")
    participations = db.relationship("TripParticipant", back_populates="student")

    # Secondary indexes (see schema.sql for the feature each one supports)
    __table_args__ = (db.Index("idx_students_name", "name"),)


class Destination(db.Model):
    __tablename__ = "destinations"

    destination_id = db.Column(db.Integer, primary_key=True)
    city = db.Column(db.String(100), nullable=False)
    country = db.Column(db.String(100), nullable=False)

    trips = db.relationship("Trip", back_populates="destination")

    __table_args__ = (
        db.UniqueConstraint("city", "country", name="city"),
        db.Index("idx_destinations_country_city", "country", "city"),
    )


class TripCategory(db.Model):
    __tablename__ = "tripcategories"

    category_id = db.Column(db.Integer, primary_key=True)
    category_name = db.Column(db.String(100), nullable=False, unique=True)

    trips = db.relationship("Trip", back_populates="category")


class Trip(db.Model):
    __tablename__ = "trips"

    trip_id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    organiser_id = db.Column(
        db.Integer, db.ForeignKey("students.student_id"), nullable=False
    )
    destination_id = db.Column(
        db.Integer, db.ForeignKey("destinations.destination_id"), nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("tripcategories.category_id"), nullable=False
    )
    departure_date = db.Column(db.Date, nullable=False)
    return_date = db.Column(db.Date, nullable=False)
    budget_per_person = db.Column(db.Numeric(10, 2), nullable=False)
    max_participants = db.Column(db.Integer, nullable=False)

    organiser = db.relationship("Student", back_populates="organised_trips")
    destination = db.relationship("Destination", back_populates="trips")
    category = db.relationship("TripCategory", back_populates="trips")

    # MySQL's ON DELETE CASCADE removes these rows when a trip is deleted.
    participants = db.relationship(
        "TripParticipant",
        back_populates="trip",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    activities = db.relationship(
        "Activity",
        back_populates="trip",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        db.Index("idx_trips_departure", "departure_date"),
        db.Index("idx_trips_budget", "budget_per_person"),
    )


class TripParticipant(db.Model):
    __tablename__ = "tripparticipants"

    trip_id = db.Column(
        db.Integer, db.ForeignKey("trips.trip_id", ondelete="CASCADE"), primary_key=True
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("students.student_id"), primary_key=True
    )
    status = db.Column(
        db.Enum("confirmed", "waitlisted", "cancelled"),
        nullable=False,
        server_default="confirmed",
    )
    joined_at = db.Column(
        db.DateTime, nullable=False, server_default=db.text("CURRENT_TIMESTAMP")
    )

    trip = db.relationship("Trip", back_populates="participants")
    student = db.relationship("Student", back_populates="participations")

    __table_args__ = (
        db.Index("idx_tp_trip_status_joined", "trip_id", "status", "joined_at"),
    )


class Activity(db.Model):
    __tablename__ = "activities"

    activity_id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(
        db.Integer, db.ForeignKey("trips.trip_id", ondelete="CASCADE"), nullable=False
    )
    activity_name = db.Column(db.String(150), nullable=False)
    activity_date = db.Column(db.Date, nullable=False)
    estimated_cost = db.Column(db.Numeric(10, 2), nullable=False)

    trip = db.relationship("Trip", back_populates="activities")

    __table_args__ = (
        db.Index("idx_activities_trip_date", "trip_id", "activity_date"),
    )
