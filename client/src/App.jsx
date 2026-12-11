import { useState } from "react";
import DiscoverTrips from "./pages/DiscoverTrips";
import ManageTrips from "./pages/ManageTrips";
import ReportsPage from "./pages/ReportsPage";
import "./App.css";

const TABS = [
  { id: "discover", label: "Discover Trips" },
  { id: "manage", label: "Manage Trips" },
  { id: "reports", label: "Reports" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("discover");

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark">TM</span>
          <h1>TripMates</h1>
        </div>
        <nav className="tabs">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              className={tab.id === activeTab ? "tab active" : "tab"}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="app-main">
        {activeTab === "discover" && <DiscoverTrips />}
        {activeTab === "manage" && <ManageTrips />}
        {activeTab === "reports" && <ReportsPage />}
      </main>
    </div>
  );
}