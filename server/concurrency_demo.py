"""Concurrency demo: two students try to take the LAST spot at the same moment.

Usage (the Flask server must be running):
    python concurrency_demo.py                       # local, http://127.0.0.1:5001
    python concurrency_demo.py https://<cloud-url>   # deployed app

What it does:
1. Creates a temporary trip with max_participants = 1 (one spot).
2. Starts two threads that send "add participant" requests at the same time
   (a Barrier releases them together).
3. Prints both responses and the final participant list.
4. Deletes the temporary trip (its participants are removed by ON DELETE CASCADE).

Expected: exactly one student is "confirmed" and the other is "waitlisted".
Why: add_participant() in app.py locks the trip row with SELECT ... FOR UPDATE
before counting confirmed participants, so the second transaction waits until
the first commits and then sees the spot is taken. Without that lock both
could read "0 of 1 confirmed" and both be confirmed.
Uses only the Python standard library.
"""
import json
import sys
import threading
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5001").rstrip("/")
API = BASE + "/api"


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


def main():
    students = call("GET", "/students")[1]
    destination = call("GET", "/destinations")[1][0]
    category = call("GET", "/categories")[1][0]
    organiser, first, second = students[0], students[1], students[2]

    status, trip = call("POST", "/trips", {
        "title": "Concurrency demo (temporary)",
        "organiser_id": organiser["student_id"],
        "destination_id": destination["destination_id"],
        "category_id": category["category_id"],
        "departure_date": "2027-01-10",
        "return_date": "2027-01-12",
        "budget_per_person": 100,
        "max_participants": 1,
    })
    if status != 201:
        sys.exit(f"Could not create the demo trip: {status} {trip}")
    trip_id = trip["trip_id"]
    print(f"Created trip {trip_id} with ONE spot. Two students now race for it...\n")

    try:
        barrier = threading.Barrier(2)
        results = {}

        def join(student):
            barrier.wait()  # both threads send their request at the same moment
            results[student["name"]] = call(
                "POST", f"/trips/{trip_id}/participants",
                {"student_id": student["student_id"]},
            )

        threads = [threading.Thread(target=join, args=(s,)) for s in (first, second)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        for name, (code, body) in results.items():
            print(f"  {name}: HTTP {code} -> {body.get('message') or body.get('error')}")

        details = call("GET", f"/trips/{trip_id}/details")[1]
        print(f"\nFinal state: {details['spots_taken']} of {details['max_participants']} "
              f"spot(s) taken, {details['waitlisted']} waitlisted")
        for p in details["participants"]:
            print(f"  - {p['name']}: {p['status']}")
        ok = details["spots_taken"] == 1 and details["waitlisted"] == 1
        print("\nRESULT:", "correct, the trip was never over capacity." if ok
              else "UNEXPECTED, check the locking code!")
    finally:
        call("DELETE", f"/trips/{trip_id}")
        print(f"\nDeleted temporary trip {trip_id}.")


if __name__ == "__main__":
    main()
