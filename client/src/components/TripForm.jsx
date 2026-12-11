import { useEffect, useState } from "react";
import { api } from "../api";

const EMPTY_FORM = {
  title: "",
  organiser_id: "",
  destination_id: "",
  category_id: "",
  departure_date: "",
  return_date: "",
  budget_per_person: "",
  max_participants: "",
};

// Turn a trip from the API into the string values the form inputs use.
function formFromTrip(trip) {
  return {
    title: trip.title,
    organiser_id: String(trip.organiser.student_id),
    destination_id: String(trip.destination.destination_id),
    category_id: String(trip.category.category_id),
    departure_date: trip.departure_date,
    return_date: trip.return_date,
    budget_per_person: String(trip.budget_per_person),
    max_participants: String(trip.max_participants),
  };
}

function Field({ label, error, children }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}

// trip = null means "create a new trip"; otherwise the trip being edited.
export default function TripForm({ trip, onSaved, onCancel }) {
  const [form, setForm] = useState(trip ? formFromTrip(trip) : EMPTY_FORM);
  const [options, setOptions] = useState({
    students: [],
    destinations: [],
    categories: [],
  });
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  // REQUIREMENT 3: the dropdown options come from the database, not from code.
  useEffect(() => {
    let cancelled = false;

    Promise.all([api.getStudents(), api.getDestinations(), api.getCategories()])
      .then(([students, destinations, categories]) => {
        if (!cancelled) setOptions({ students, destinations, categories });
      })
      .catch((err) => {
        if (!cancelled) setLoadError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoadingOptions(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  function handleChange(event) {
    const { name, value } = event.target;
    setForm((previous) => ({ ...previous, [name]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setFieldErrors({});
    setFormError("");

    try {
      // The backend validates everything and returns field-level messages.
      const saved = trip
        ? await api.updateTrip(trip.trip_id, form)
        : await api.createTrip(form);
      onSaved(saved, trip ? "updated" : "created");
    } catch (err) {
      setFieldErrors(err.fields || {});
      setFormError(err.message);
      setSaving(false);
    }
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <h3>{trip ? `Edit trip: ${trip.title}` : "Create a new trip"}</h3>

      {loadError && <p className="status-message error">{loadError}</p>}
      {formError && !Object.keys(fieldErrors).length && (
        <p className="status-message error">{formError}</p>
      )}

      <div className="form-grid">
        <Field label="Title" error={fieldErrors.title}>
          <input
            name="title"
            value={form.title}
            onChange={handleChange}
            maxLength={150}
            required
          />
        </Field>

        <Field label="Organiser" error={fieldErrors.organiser_id}>
          <select
            name="organiser_id"
            value={form.organiser_id}
            onChange={handleChange}
            disabled={loadingOptions}
            required
          >
            <option value="">
              {loadingOptions ? "Loading..." : "Select organiser..."}
            </option>
            {options.students.map((student) => (
              <option key={student.student_id} value={student.student_id}>
                {student.name}
              </option>
            ))}
          </select>
          <span className="field-hint">
            Demonstration selector only. TripMates has no login, so pick who is
            organising this trip. This is not real authentication.
          </span>
        </Field>

        <Field label="Destination" error={fieldErrors.destination_id}>
          <select
            name="destination_id"
            value={form.destination_id}
            onChange={handleChange}
            disabled={loadingOptions}
            required
          >
            <option value="">
              {loadingOptions ? "Loading..." : "Select destination..."}
            </option>
            {options.destinations.map((destination) => (
              <option
                key={destination.destination_id}
                value={destination.destination_id}
              >
                {destination.city}, {destination.country}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Category" error={fieldErrors.category_id}>
          <select
            name="category_id"
            value={form.category_id}
            onChange={handleChange}
            disabled={loadingOptions}
            required
          >
            <option value="">
              {loadingOptions ? "Loading..." : "Select category..."}
            </option>
            {options.categories.map((category) => (
              <option key={category.category_id} value={category.category_id}>
                {category.category_name}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Departure date" error={fieldErrors.departure_date}>
          <input
            type="date"
            name="departure_date"
            value={form.departure_date}
            onChange={handleChange}
            required
          />
        </Field>

        <Field label="Return date" error={fieldErrors.return_date}>
          <input
            type="date"
            name="return_date"
            value={form.return_date}
            onChange={handleChange}
            required
          />
        </Field>

        <Field label="Budget per person ($)" error={fieldErrors.budget_per_person}>
          <input
            type="number"
            name="budget_per_person"
            value={form.budget_per_person}
            onChange={handleChange}
            min="0"
            step="0.01"
            required
          />
        </Field>

        <Field label="Maximum participants" error={fieldErrors.max_participants}>
          <input
            type="number"
            name="max_participants"
            value={form.max_participants}
            onChange={handleChange}
            min="1"
            step="1"
            required
          />
        </Field>
      </div>

      <div className="form-actions">
        <button
          type="submit"
          className="btn btn-primary"
          disabled={saving || loadingOptions}
        >
          {saving ? "Saving..." : trip ? "Save changes" : "Create trip"}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}