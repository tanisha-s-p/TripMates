import { useEffect, useState } from "react";
import { api } from "../api";
import TripCard from "../components/TripCard";
import TripDetails from "../components/TripDetails";

export default function DiscoverTrips() {
  const [trips, setTrips] = useState([]);
  const [detailsId, setDetailsId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    api
      .getTrips()
      .then((data) => {
        if (!cancelled) setTrips(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section>
      <div className="hero">
        <h2>Where are you going this semester?</h2>
        <p>
          Find a trip planned by another exchange student, or organise your
          own from the Manage Trips tab.
        </p>
        {!loading && !error && trips.length > 0 && (
          <p className="hero-count">
            {trips.length} {trips.length === 1 ? "trip" : "trips"} planned by
            exchange students
          </p>
        )}
      </div>

      {loading && <p className="status-message">Loading trips...</p>}
      {error && <p className="status-message error">{error}</p>}
      {!loading && !error && trips.length === 0 && (
        <p className="status-message">
          No trips yet. Create the first one from the Manage Trips tab.
        </p>
      )}

      <div className="trip-grid">
        {trips.map((trip) => (
          <TripCard
            key={trip.trip_id}
            trip={trip}
            onViewDetails={setDetailsId}
          />
        ))}
      </div>

      {detailsId !== null && (
        <TripDetails tripId={detailsId} onClose={() => setDetailsId(null)} />
      )}
    </section>
  );
}