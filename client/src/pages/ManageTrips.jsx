import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import TripDetails from "../components/TripDetails";
import TripForm from "../components/TripForm";
import { formatDate, formatMoney } from "../format";

export default function ManageTrips() {
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // null = form closed, "new" = creating, or the trip object being edited
  const [editing, setEditing] = useState(null);
  const [detailsId, setDetailsId] = useState(null);

  const loadTrips = useCallback(async () => {
    try {
      setTrips(await api.getTrips());
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTrips();
  }, [loadTrips]);

  function handleSaved(saved, action) {
    setEditing(null);
    setNotice(`Trip "${saved.title}" was ${action}.`);
    loadTrips();
  }

  async function handleDelete(trip) {
    // Counts come from the API. MySQL's ON DELETE CASCADE removes these rows.
    const people = trip.participant_total;
    const activities = trip.activity_count;
    const confirmed = window.confirm(
      `Delete "${trip.title}"?\n\n` +
        `This will also delete ${people} participant ${people === 1 ? "record" : "records"} ` +
        `and ${activities} ${activities === 1 ? "activity" : "activities"}.\n` +
        `This cannot be undone.`
    );
    if (!confirmed) return;

    try {
      await api.deleteTrip(trip.trip_id);
      setNotice(`Trip "${trip.title}" was deleted.`);
      await loadTrips();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section>
      <div className="page-heading page-heading-row">
        <div>
          <h2>Manage Trips</h2>
          <p>Create, edit and delete trips. Changes are saved to MySQL.</p>
        </div>
        {editing === null && (
          <button
            className="btn btn-primary"
            onClick={() => {
              setNotice("");
              setEditing("new");
            }}
          >
            + Create Trip
          </button>
        )}
      </div>

      {notice && <p className="notice">{notice}</p>}

      {editing !== null && (
        <TripForm
          key={editing === "new" ? "new" : editing.trip_id}
          trip={editing === "new" ? null : editing}
          onSaved={handleSaved}
          onCancel={() => setEditing(null)}
        />
      )}

      {loading && <p className="status-message">Loading trips...</p>}
      {error && <p className="status-message error">{error}</p>}

      {!loading && trips.length > 0 && (
        <div className="table-wrap">
          <table className="trip-table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Destination</th>
                <th>Category</th>
                <th>Dates</th>
                <th>Organiser</th>
                <th>Budget</th>
                <th>Max</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {trips.map((trip) => (
                <tr key={trip.trip_id}>
                  <td className="cell-title">{trip.title}</td>
                  <td>
                    {trip.destination.city}, {trip.destination.country}
                  </td>
                  <td>{trip.category.category_name}</td>
                  <td>
                    {formatDate(trip.departure_date)} to{" "}
                    {formatDate(trip.return_date)}
                  </td>
                  <td>{trip.organiser.name}</td>
                  <td>{formatMoney(trip.budget_per_person)}</td>
                  <td>{trip.max_participants}</td>
                  <td className="cell-actions">
                    <button
                      className="btn btn-secondary btn-small"
                      onClick={() => setDetailsId(trip.trip_id)}
                    >
                      View
                    </button>
                    <button
                      className="btn btn-secondary btn-small"
                      onClick={() => {
                        setNotice("");
                        setEditing(trip);
                        window.scrollTo({ top: 0, behavior: "smooth" });
                      }}
                    >
                      Edit
                    </button>
                    <button
                      className="btn btn-danger btn-small"
                      onClick={() => handleDelete(trip)}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loading && !error && trips.length === 0 && (
        <p className="status-message">No trips yet. Create the first one.</p>
      )}

      {detailsId !== null && (
        <TripDetails
          tripId={detailsId}
          onClose={() => setDetailsId(null)}
          editable
          onChanged={loadTrips}
        />
      )}
    </section>
  );
}