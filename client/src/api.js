// All communication with the Flask backend lives in this file.
// Locally the Vite dev server talks to Flask on port 5001. In the cloud the
// built app is served by Flask itself, so the API is on the same origin.
const API_BASE =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:5001/api" : "/api");

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new Error(
      "Cannot reach the server. Check that the Flask backend is running."
    );
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const error = new Error(data?.error || `Request failed (${response.status})`);
    error.status = response.status;
    error.fields = data?.fields || {};
    throw error;
  }
  return data;
}

export const api = {
  // Trips
  getTrips: () => request("/trips"),
  getTrip: (id) => request(`/trips/${id}`),
  getTripDetails: (id) => request(`/trips/${id}/details`),

  // Participants of one trip
  getEligibleStudents: (tripId) => request(`/trips/${tripId}/eligible-students`),
  addParticipant: (tripId, studentId) =>
    request(`/trips/${tripId}/participants`, {
      method: "POST",
      body: JSON.stringify({ student_id: studentId }),
    }),
  updateParticipant: (tripId, studentId, status) =>
    request(`/trips/${tripId}/participants/${studentId}`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    }),
  removeParticipant: (tripId, studentId) =>
    request(`/trips/${tripId}/participants/${studentId}`, { method: "DELETE" }),

  // Activities of one trip
  addActivity: (tripId, activity) =>
    request(`/trips/${tripId}/activities`, {
      method: "POST",
      body: JSON.stringify(activity),
    }),
  updateActivity: (tripId, activityId, activity) =>
    request(`/trips/${tripId}/activities/${activityId}`, {
      method: "PUT",
      body: JSON.stringify(activity),
    }),
  deleteActivity: (tripId, activityId) =>
    request(`/trips/${tripId}/activities/${activityId}`, { method: "DELETE" }),
  createTrip: (trip) =>
    request("/trips", { method: "POST", body: JSON.stringify(trip) }),
  updateTrip: (id, trip) =>
    request(`/trips/${id}`, { method: "PUT", body: JSON.stringify(trip) }),
  deleteTrip: (id) => request(`/trips/${id}`, { method: "DELETE" }),

  // Lookup lists that build the dropdowns (loaded from the database)
  getDestinations: () => request("/destinations"),
  getCategories: () => request("/categories"),
  getStudents: () => request("/students"),

  // Report: only non-empty filters are sent
  getTripsReport: (filters = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== "" && value !== null && value !== undefined) {
        params.append(key, value);
      }
    });
    const query = params.toString();
    return request(`/reports/trips${query ? `?${query}` : ""}`);
  },
};