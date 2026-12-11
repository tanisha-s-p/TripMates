import { useState } from "react";
import { api } from "../api";

// Add a new activity (activity = null) or edit an existing one.
// The backend validates everything and returns field errors.
export default function ActivityForm({ trip, activity, onSaved, onCancel }) {
  const [values, setValues] = useState({
    activity_name: activity?.activity_name ?? "",
    activity_date: activity?.activity_date ?? trip.departure_date,
    estimated_cost: activity ? String(activity.estimated_cost) : "",
  });
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  function handleChange(event) {
    const { name, value } = event.target;
    setValues((current) => ({ ...current, [name]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setFieldErrors({});
    setError("");
    try {
      const result = activity
        ? await api.updateActivity(trip.trip_id, activity.activity_id, values)
        : await api.addActivity(trip.trip_id, values);
      onSaved(result.message);
    } catch (err) {
      setFieldErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "" : err.message);
      setSaving(false);
    }
  }

  return (
    <form className="activity-form" onSubmit={handleSubmit} noValidate>
      <label className="field">
        <span className="field-label">Activity</span>
        <input
          name="activity_name"
          value={values.activity_name}
          onChange={handleChange}
          placeholder="e.g. CN Tower"
        />
        {fieldErrors.activity_name && (
          <span className="field-error">{fieldErrors.activity_name}</span>
        )}
      </label>

      <label className="field">
        <span className="field-label">Date</span>
        {/* min and max only limit the date picker; the backend enforces the rule */}
        <input
          type="date"
          name="activity_date"
          value={values.activity_date}
          min={trip.departure_date}
          max={trip.return_date}
          onChange={handleChange}
        />
        {fieldErrors.activity_date && (
          <span className="field-error">{fieldErrors.activity_date}</span>
        )}
      </label>

      <label className="field">
        <span className="field-label">Estimated cost per person (USD)</span>
        <input
          type="number"
          name="estimated_cost"
          value={values.estimated_cost}
          min="0"
          step="0.01"
          onChange={handleChange}
          placeholder="0.00"
        />
        {fieldErrors.estimated_cost && (
          <span className="field-error">{fieldErrors.estimated_cost}</span>
        )}
      </label>

      {error && <p className="field-error">{error}</p>}

      <div className="activity-form-actions">
        <button className="btn btn-primary btn-small" type="submit" disabled={saving}>
          {activity ? "Save" : "Add activity"}
        </button>
        <button
          className="btn btn-secondary btn-small"
          type="button"
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
