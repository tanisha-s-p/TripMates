# TripMates

A web app for exchange students to find, organise and join trips (CS348 semester project).

- **Live app:** https://tripmates-353331674769.us-central1.run.app (Google Cloud Run + Cloud SQL for MySQL 8.0)
- **Stack:** React (Vite) · Flask + SQLAlchemy · MySQL 8.0 (InnoDB)

## Run locally
1. In MySQL, run `schema.sql` (it creates the tables and indexes), then add data.
2. `cd server`, run `pip install -r requirements.txt`, copy `.env.example` to `.env` and fill in your MySQL login, then run `python app.py` (port 5001).
3. `cd client`, then `npm install` and `npm run dev` (http://localhost:5173).

## Stage 3 notes
**SQL injection:** every query is built with SQLAlchemy and sends user values as bound parameters, never pasted into SQL text. All input is also type-checked before use (`parse_int`, `parse_date`, `parse_money`, `<int:>` routes). Run with `SQL_ECHO=1` to see the placeholders and parameters in the log. In the cloud, the app's database user can only SELECT, INSERT, UPDATE and DELETE.

**Indexes** (in `schema.sql`; run `server/explain_indexes.py` to see EXPLAIN):

| Index | Supports |
|---|---|
| `trips(departure_date)` | Report date range; trip lists ordered by date |
| `trips(budget_per_person)` | Report budget range |
| `tripparticipants(trip_id, status, joined_at)` | Confirmed/waitlist counts on each trip card, capacity checks, report fill rate, waitlist promotion order |
| `activities(trip_id, activity_date)` | Trip details activity list ordered by date |
| `students(name)`, `destinations(country, city)` | Dropdowns ordered by name and by country, city |

**Transactions:** each request is one transaction, with commit on success and rollback on any error. The isolation level is REPEATABLE READ, so the report's list and statistics read the same snapshot. Writes that depend on a trip's capacity or dates first lock the trip row (`SELECT ... FOR UPDATE`), so two people can't take the last spot at once. `server/concurrency_demo.py` shows this.

## AI Usage
- **Tools:** Claude Code (Anthropic). _[Add any others you used, e.g. ChatGPT or Copilot.]_
- **Tasks it helped with:** _[Stages 1–2: fill in.]_ Stage 3: choosing indexes and writing the EXPLAIN script, the concurrency test script, setting the isolation level, and the Google Cloud deployment (Dockerfile, Cloud SQL connection, gcloud commands).
- **How I verified it:**
  - I ran EXPLAIN on the real data. Some queries still use the primary key because the tables are small.
  - I ran the SQL injection attempts and the concurrency test locally and on the live site.
  - I checked the SQLAlchemy, PyMySQL and MySQL 8.0 documentation.
  - I fixed things the AI got wrong. MySQL had already dropped an index the AI tried to drop, and PyMySQL escapes parameters on the client rather than using prepared statements.
