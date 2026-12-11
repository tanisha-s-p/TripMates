import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate, formatMoney } from "../format";

const NO_FILTERS = {
  start_date: "",
  end_date: "",
  destination_id: "",
  category_id: "",
  min_budget: "",
  max_budget: "",
  only_available: false,
};

function StatCard({ label, value }) {
  return (
    <div className="stat-card">
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}

export default function ReportsPage() {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [destinations, setDestinations] = useState([]);
  const [categories, setCategories] = useState([]);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});

  // REQUIREMENT 3: the filter dropdowns are built from database rows.
  useEffect(() => {
    let cancelled = false;

    Promise.all([api.getDestinations(), api.getCategories()])
      .then(([destinationRows, categoryRows]) => {
        if (cancelled) return;
        setDestinations(destinationRows);
        setCategories(categoryRows);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Ask the backend for a report. The backend filters and calculates.
  async function runReport(activeFilters) {
    setLoading(true);
    setError("");
    setFieldErrors({});

    try {
      setReport(
        await api.getTripsReport({
          ...activeFilters,
          // Send "1" when ticked; an empty value is left out of the URL.
          only_available: activeFilters.only_available ? "1" : "",
        })
      );
    } catch (err) {
      setFieldErrors(err.fields || {});
      setError(Object.keys(err.fields || {}).length ? "" : err.message);
    } finally {
      setLoading(false);
    }
  }

  // Default view: no filters, so every trip is shown.
  useEffect(() => {
    runReport(NO_FILTERS);
  }, []);

  function handleChange(event) {
    const { name, value, type, checked } = event.target;
    setFilters((previous) => ({
      ...previous,
      [name]: type === "checkbox" ? checked : value,
    }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    runReport(filters);
  }

  function handleReset() {
    setFilters(NO_FILTERS);
    runReport(NO_FILTERS);
  }

  const stats = report?.statistics;

  return (
    <section>
      <div className="page-heading">
        <h2>Reports</h2>
        <p>
          Choose filters to see matching trips and statistics. Leave a filter
          empty to include everything.
        </p>
      </div>

      <form className="trip-form" onSubmit={handleSubmit}>
        <div className="form-grid">
          <label className="field">
            <span className="field-label">Departing from</span>
            <input
              type="date"
              name="start_date"
              value={filters.start_date}
              onChange={handleChange}
            />
            {fieldErrors.start_date && (
              <span className="field-error">{fieldErrors.start_date}</span>
            )}
          </label>

          <label className="field">
            <span className="field-label">Departing until</span>
            <input
              type="date"
              name="end_date"
              value={filters.end_date}
              onChange={handleChange}
            />
            {fieldErrors.end_date && (
              <span className="field-error">{fieldErrors.end_date}</span>
            )}
          </label>

          <label className="field">
            <span className="field-label">Destination</span>
            <select
              name="destination_id"
              value={filters.destination_id}
              onChange={handleChange}
            >
              <option value="">All destinations</option>
              {destinations.map((destination) => (
                <option
                  key={destination.destination_id}
                  value={destination.destination_id}
                >
                  {destination.city}, {destination.country}
                </option>
              ))}
            </select>
            {fieldErrors.destination_id && (
              <span className="field-error">{fieldErrors.destination_id}</span>
            )}
          </label>

          <label className="field">
            <span className="field-label">Category</span>
            <select
              name="category_id"
              value={filters.category_id}
              onChange={handleChange}
            >
              <option value="">All categories</option>
              {categories.map((category) => (
                <option key={category.category_id} value={category.category_id}>
                  {category.category_name}
                </option>
              ))}
            </select>
            {fieldErrors.category_id && (
              <span className="field-error">{fieldErrors.category_id}</span>
            )}
          </label>

          <label className="field">
            <span className="field-label">Budget per person from ($)</span>
            <input
              type="number"
              name="min_budget"
              min="0"
              step="0.01"
              placeholder="Any"
              value={filters.min_budget}
              onChange={handleChange}
            />
            {fieldErrors.min_budget && (
              <span className="field-error">{fieldErrors.min_budget}</span>
            )}
          </label>

          <label className="field">
            <span className="field-label">Budget per person up to ($)</span>
            <input
              type="number"
              name="max_budget"
              min="0"
              step="0.01"
              placeholder="Any"
              value={filters.max_budget}
              onChange={handleChange}
            />
            {fieldErrors.max_budget && (
              <span className="field-error">{fieldErrors.max_budget}</span>
            )}
          </label>

          <label className="checkbox-field">
            <input
              type="checkbox"
              name="only_available"
              checked={filters.only_available}
              onChange={handleChange}
            />
            Only trips with free spots
            {fieldErrors.only_available && (
              <span className="field-error">{fieldErrors.only_available}</span>
            )}
          </label>
        </div>

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Generating..." : "Generate Report"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleReset}
            disabled={loading}
          >
            Reset filters
          </button>
        </div>
      </form>

      {error && <p className="status-message error">{error}</p>}

      {report && (
        <>
          <div className="stat-grid">
            <StatCard label="Matching trips" value={stats.trip_count} />
            <StatCard
              label="Average budget per person"
              value={
                stats.average_budget_per_person === null
                  ? "N/A"
                  : formatMoney(stats.average_budget_per_person)
              }
            />
            <StatCard
              label="Distinct destinations"
              value={stats.distinct_destinations}
            />
            <StatCard
              label="Average trip length"
              value={
                stats.average_trip_length_days === null
                  ? "N/A"
                  : `${stats.average_trip_length_days.toFixed(1)} days`
              }
            />
            <StatCard
              label="Average fill rate"
              value={
                stats.average_fill_rate_percent === null
                  ? "N/A"
                  : `${stats.average_fill_rate_percent.toFixed(1)}%`
              }
            />
            <StatCard
              label="Confirmed travellers"
              value={stats.confirmed_travellers}
            />
          </div>

          {report.trips.length === 0 ? (
            <p className="status-message">No trips match these filters.</p>
          ) : (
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
                    <th>Spots</th>
                  </tr>
                </thead>
                <tbody>
                  {report.trips.map((trip) => (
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
                      <td>
                        {trip.spots_taken} of {trip.max_participants}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}