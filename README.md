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
**Tools used:** I used ChatGPT and Claude Code. ChatGPT was mainly used for understanding concepts and debugging, while Claude Code was used more extensively during Stage 3.

**What the AI assisted with:** During Stages 1–2, AI helped me with setting up SQLAlchemy models, writing SQL queries, implementing React components and fixing errors. In Stage 3, Claude Code helped identify queries that could benefit from indexes, write the indexing and concurrency test scripts, configure the transaction isolation level and prepare the cloud deployment files. It also helped with the deployment commands and drafting the documentation and demo script.

**How I verified or modified the output:** I tested the generated code myself rather than simply accepting the AI's suggestions. For example, I ran `explain_indexes.py` on the actual database and checked which indexes MySQL used. I also investigated and corrected an issue with the suggested `DROP INDEX` statement after checking the MySQL documentation. I corrected the explanation of prepared statements using the PyMySQL documentation and personally ran the SQL injection and concurrency tests. Finally, I checked the explanations about isolation levels and locking against the MySQL documentation. Overall, I used AI to speed up development but still reviewed, tested and corrected its output myself.