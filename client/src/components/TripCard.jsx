import { formatDate, formatMoney } from "../format";

export default function TripCard({ trip, onViewDetails }) {
  return (
    <article className="ticket">
      <div className="ticket-main">
        <span className="ticket-category">{trip.category.category_name}</span>
        <h3 className="ticket-city">{trip.destination.city}</h3>
        <p className="ticket-country">{trip.destination.country}</p>

        <p className="ticket-title">{trip.title}</p>
        <p className="ticket-meta">Organised by {trip.organiser.name}</p>
        {/* spots_taken counts confirmed participants; the organiser is not a participant row */}
        <p className="ticket-meta">
          {trip.spots_taken} of {trip.max_participants} spots taken
          {trip.waitlisted > 0 && ` · ${trip.waitlisted} waitlisted`}
        </p>
        <button
          className="btn btn-secondary btn-small ticket-details-btn"
          onClick={() => onViewDetails(trip.trip_id)}
        >
          View details
        </button>
      </div>

      <div className="ticket-stub">
        <div>
          <span className="stub-label">Departs</span>
          <span className="stub-value">{formatDate(trip.departure_date)}</span>
        </div>
        <div>
          <span className="stub-label">Returns</span>
          <span className="stub-value">{formatDate(trip.return_date)}</span>
        </div>
        <div className="stub-price">
          {formatMoney(trip.budget_per_person)}
          <small>per person</small>
        </div>
      </div>
    </article>
  );
}