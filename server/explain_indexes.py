"""Show which index MySQL uses for each important TripMates query (Stage 3).

Run from the server folder:   python explain_indexes.py

Each query below is the SQL that SQLAlchemy generates in app.py (shown with
example values), run through EXPLAIN. For each table access the script prints:
  type           how rows are found: ref/range = index lookup, index = index
                 scan in index order, ALL = full table scan
  possible_keys  indexes MySQL considered
  key            the index MySQL actually chose
  Extra          e.g. "Using index" (answered from the index alone) or
                 "Using filesort" (an extra sort step was needed)

Note: the sample tables are tiny (a handful of rows), and for tables that
small MySQL sometimes prefers a full scan because it is just as fast. The
possible_keys column still shows that the index applies; with more rows the
optimizer switches to it.
"""
from sqlalchemy import text

from app import app
from models import db

QUERIES = [
    (
        "Reports tab: departure date + budget range, ordered by date",
        "SELECT trip_id, title FROM trips "
        "WHERE departure_date >= '2026-12-01' "
        "AND budget_per_person BETWEEN 200 AND 300 "
        "ORDER BY departure_date, trip_id",
    ),
    (
        "Discover / Manage Trips: all trips ordered by departure date",
        "SELECT trip_id, title FROM trips ORDER BY departure_date, trip_id",
    ),
    (
        "Reports tab: destination filter (existing foreign key index)",
        "SELECT trip_id FROM trips WHERE destination_id = {trip_dest}",
    ),
    (
        "Reports tab: fill rate / confirmed travellers / only-available subquery",
        "SELECT t.trip_id, (SELECT COUNT(*) FROM tripparticipants tp "
        "WHERE tp.trip_id = t.trip_id AND tp.status = 'confirmed') AS confirmed "
        "FROM trips t",
    ),
    (
        "count_confirmed: capacity check on every join / status change / removal",
        "SELECT COUNT(*) FROM tripparticipants "
        "WHERE trip_id = {trip_id} AND status = 'confirmed'",
    ),
    (
        "load_trip_counts: spots taken + waitlisted on every trip card",
        "SELECT trip_id, status, COUNT(*) FROM tripparticipants "
        "WHERE trip_id IN ({trip_ids}) GROUP BY trip_id, status",
    ),
    (
        "promote_from_waitlist: earliest waitlisted student first",
        "SELECT trip_id, student_id FROM tripparticipants "
        "WHERE trip_id = {trip_id} AND status = 'waitlisted' "
        "ORDER BY joined_at, student_id LIMIT 1",
    ),
    (
        "Trip details panel: activities ordered by date",
        "SELECT activity_id, activity_name FROM activities "
        "WHERE trip_id = {trip_id} ORDER BY activity_date, activity_id",
    ),
    (
        "Organiser / Add student dropdown",
        "SELECT student_id, name FROM students ORDER BY name",
    ),
    (
        "Destination dropdown",
        "SELECT destination_id, city, country FROM destinations "
        "ORDER BY country, city",
    ),
    (
        "Category dropdown (existing UNIQUE index on category_name)",
        "SELECT category_id, category_name FROM tripcategories "
        "ORDER BY category_name",
    ),
]

COLUMNS = ("table", "type", "possible_keys", "key", "Extra")


def main():
    with app.app_context():
        # Example values taken from the current data (constants, not user input).
        trip_id, trip_dest = db.session.execute(
            text("SELECT trip_id, destination_id FROM trips ORDER BY trip_id LIMIT 1")
        ).one()
        trip_ids = ", ".join(
            str(row[0])
            for row in db.session.execute(text("SELECT trip_id FROM trips")).all()
        )
        values = {"trip_id": trip_id, "trip_dest": trip_dest, "trip_ids": trip_ids}

        for title, sql in QUERIES:
            sql = sql.format(**values)
            print(f"\n=== {title}\n    {sql}")
            result = db.session.execute(text("EXPLAIN " + sql))
            keys = list(result.keys())
            for row in result.all():
                info = dict(zip(keys, row))
                print("    " + " | ".join(f"{c}={info.get(c)}" for c in COLUMNS))


if __name__ == "__main__":
    main()
