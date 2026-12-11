import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate, formatMoney } from "../format";
import ActivityForm from "./ActivityForm";

// Which status changes each participant row offers. The backend decides
// whether the change is allowed (for example, "Trip is full").
const STATUS_ACTIONS = {
  confirmed: [{ status: "cancelled", label: "Cancel" }],
  waitlisted: [
    { status: "confirmed", label: "Confirm" },
    { status: "cancelled", label: "Cancel" },
  ],
  cancelled: [
    { status: "confirmed", label: "Confirm" },
    { status: "waitlisted", label: "Waitlist" },
  ],
};

// Panel showing one trip's participants and activities.
// editable = true (Manage Trips) adds controls for managing participants.
export default function TripDetails({ tripId, onClose, editable = false, onChanged }) {
  const [trip, setTrip] = useState(null);
  const [eligible, setEligible] = useState([]);
  const [selectedStudent, setSelectedStudent] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  // null = no activity form open, "new" = adding, or the activity_id being edited
  const [editingActivity, setEditingActivity] = useState(null);
  // Changing this number makes the effect below reload the data.
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;

    Promise.all([
      api.getTripDetails(tripId),
      // The "Add student" dropdown is built from the database.
      editable ? api.getEligibleStudents(tripId) : Promise.resolve([]),
    ])
      .then(([details, students]) => {
        if (cancelled) return;
        setTrip(details);
        setEligible(students);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });

    return () => {
      cancelled = true;
    };
  }, [tripId, editable, reloadKey]);

  // Close with the Escape key
  useEffect(() => {
    function handleKey(event) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [onClose]);

  // Run one participant change, then show the backend's message and reload.
  async function runAction(action) {
    setBusy(true);
    setMessage("");
    setActionError("");
    try {
      const result = await action();
      setMessage(result.message);
      setReloadKey((key) => key + 1);
      onChanged?.();
    } catch (err) {
      setActionError(Object.values(err.fields || {})[0] || err.message);
    } finally {
      setBusy(false);
    }
  }

  // Called by ActivityForm after a successful save
  function handleActivitySaved(savedMessage) {
    setEditingActivity(null);
    setActionError("");
    setMessage(savedMessage);
    setReloadKey((key) => key + 1);
    onChanged?.();
  }

  function handleDeleteActivity(activity) {
    const confirmed = window.confirm(`Delete "${activity.activity_name}"?`);
    if (!confirmed) return;
    runAction(() => api.deleteActivity(tripId, activity.activity_id));
  }

  function handleAdd(event) {
    event.preventDefault();
    runAction(async () => {
      const result = await api.addParticipant(tripId, Number(selectedStudent));
      setSelectedStudent("");
      return result;
    });
  }

  function handleRemove(participant) {
    const confirmed = window.confirm(
      `Remove ${participant.name} from "${trip.title}"?`
    );
    if (!confirmed) return;
    runAction(() => api.removeParticipant(tripId, participant.student_id));
  }

  return (
    <div className="overlay" onClick={onClose}>
      <div
        className="details-panel"
        role="dialog"
        aria-modal="true"
        aria-label="Trip details"
        onClick={(event) => event.stopPropagation()}
      >
        <button className="details-close" onClick={onClose} aria-label="Close">
          ×
        </button>

        {!trip && !error && <p className="status-message">Loading trip...</p>}
        {error && <p className="status-message error">{error}</p>}

        {trip && (
          <>
            <span className="ticket-category">
              {trip.category.category_name}
            </span>
            <h3 className="details-title">{trip.title}</h3>
            <p className="details-sub">
              {trip.destination.city}, {trip.destination.country} ·{" "}
              {formatDate(trip.departure_date)} to{" "}
              {formatDate(trip.return_date)}
            </p>
            <p className="details-sub">
              Organised by {trip.organiser.name} ·{" "}
              {formatMoney(trip.budget_per_person)} per person
            </p>

            <h4 className="details-heading">
              Participants{" "}
              <span className="details-count">
                {trip.spots_taken} of {trip.max_participants} spots taken
                {trip.waitlisted > 0 && `, ${trip.waitlisted} waitlisted`}
              </span>
            </h4>

            {message && <p className="notice details-notice">{message}</p>}
            {actionError && <p className="field-error details-notice">{actionError}</p>}

            {editable && (
              <form className="add-participant" onSubmit={handleAdd}>
                <select
                  value={selectedStudent}
                  onChange={(event) => setSelectedStudent(event.target.value)}
                  aria-label="Student to add"
                  disabled={busy || eligible.length === 0}
                >
                  <option value="">
                    {eligible.length === 0
                      ? "Every student is already on this trip"
                      : "Select a student to add"}
                  </option>
                  {eligible.map((s) => (
                    <option key={s.student_id} value={s.student_id}>
                      {s.name}
                    </option>
                  ))}
                </select>
                <button
                  className="btn btn-primary btn-small"
                  type="submit"
                  disabled={busy || selectedStudent === ""}
                >
                  Add
                </button>
              </form>
            )}

            {trip.participants.length === 0 ? (
              <p className="details-empty">No one has joined yet.</p>
            ) : (
              <ul className="details-list">
                {trip.participants.map((p) => (
                  <li key={p.student_id}>
                    <div>
                      <strong>{p.name}</strong>
                      <span className="details-muted">{p.university}</span>
                    </div>
                    <div className="participant-actions">
                      <span className={`status-chip status-${p.status}`}>
                        {p.status}
                      </span>
                      {editable &&
                        STATUS_ACTIONS[p.status].map((action) => (
                          <button
                            key={action.status}
                            className="btn btn-secondary btn-small"
                            disabled={busy}
                            onClick={() =>
                              runAction(() =>
                                api.updateParticipant(
                                  tripId,
                                  p.student_id,
                                  action.status
                                )
                              )
                            }
                          >
                            {action.label}
                          </button>
                        ))}
                      {editable && (
                        <button
                          className="btn btn-danger btn-small"
                          disabled={busy}
                          onClick={() => handleRemove(p)}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <h4 className="details-heading">
              Activities{" "}
              <span className="details-count">
                {formatMoney(trip.total_activity_cost)} of{" "}
                {formatMoney(trip.budget_per_person)} budget per person
              </span>
            </h4>
            {/* budget_remaining is calculated by the backend */}
            {trip.budget_remaining < 0 && (
              <p className="field-error details-notice">
                Over budget by {formatMoney(-trip.budget_remaining)} per person.
              </p>
            )}

            {editable && editingActivity === null && (
              <button
                className="btn btn-secondary btn-small details-add-btn"
                onClick={() => {
                  setMessage("");
                  setEditingActivity("new");
                }}
              >
                + Add activity
              </button>
            )}
            {editable && editingActivity === "new" && (
              <ActivityForm
                trip={trip}
                activity={null}
                onSaved={handleActivitySaved}
                onCancel={() => setEditingActivity(null)}
              />
            )}

            {trip.activities.length === 0 ? (
              <p className="details-empty">No activities planned yet.</p>
            ) : (
              <ul className="details-list">
                {trip.activities.map((a) =>
                  editingActivity === a.activity_id ? (
                    <li key={a.activity_id} className="details-list-form">
                      <ActivityForm
                        trip={trip}
                        activity={a}
                        onSaved={handleActivitySaved}
                        onCancel={() => setEditingActivity(null)}
                      />
                    </li>
                  ) : (
                    <li key={a.activity_id}>
                      <div>
                        <strong>{a.activity_name}</strong>
                        <span className="details-muted">
                          {formatDate(a.activity_date)}
                        </span>
                      </div>
                      <div className="participant-actions">
                        <span className="details-cost">
                          {a.estimated_cost === 0
                            ? "Free"
                            : formatMoney(a.estimated_cost)}
                        </span>
                        {editable && (
                          <>
                            <button
                              className="btn btn-secondary btn-small"
                              disabled={busy || editingActivity !== null}
                              onClick={() => {
                                setMessage("");
                                setEditingActivity(a.activity_id);
                              }}
                            >
                              Edit
                            </button>
                            <button
                              className="btn btn-danger btn-small"
                              disabled={busy || editingActivity !== null}
                              onClick={() => handleDeleteActivity(a)}
                            >
                              Delete
                            </button>
                          </>
                        )}
                      </div>
                    </li>
                  )
                )}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  );
}
