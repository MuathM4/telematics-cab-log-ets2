import React, { useEffect, useState } from 'react';
import { TripCard } from './components/TripCard.jsx';
import { TripReport } from './components/TripReport.jsx';
import { formatDelta, formatDuration } from './utils/format.js';

function getTripIdFromPath() {
  const match = window.location.pathname.match(/^\/trip\/([^/]+)$/);
  return match ? decodeURIComponent(match[1]) : null;
}

export default function App() {
  const [selectedTripId, setSelectedTripId] = useState(getTripIdFromPath);
  const [stats, setStats] = useState(null);
  const [trips, setTrips] = useState([]);
  const [tripDetail, setTripDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const onPopState = () => {
      setSelectedTripId(getTripIdFromPath());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError('');
      try {
        if (selectedTripId) {
          const res = await fetch(`/api/trips/${encodeURIComponent(selectedTripId)}`);
          if (!res.ok) throw new Error('Trip not found.');
          const data = await res.json();
          if (active) setTripDetail(data);
        } else {
          const res = await fetch('/api/trips');
          if (!res.ok) throw new Error('Failed to load trip log.');
          const data = await res.json();
          if (active) {
            setStats(data.stats);
            setTrips(data.trips || []);
          }
        }
      } catch (err) {
        if (active) setError(err.message || 'Unexpected error.');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [selectedTripId]);

  const navigateTo = (tripId) => {
    const targetPath = tripId ? `/trip/${encodeURIComponent(tripId)}` : '/';
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, '', targetPath);
    }
    setTripDetail(null);
    setSelectedTripId(tripId);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const latestDelta = formatDelta(stats?.latest_delta_vs_14_days);

  return (
    <div className="container">
      <header className="topbar">
        <button type="button" className="brand" onClick={() => navigateTo(null)}>
          <div className="brand-mark" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M3 12h4l3-7 4 14 3-7h4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <div>
            <h1 className="brand-title">Telematics Cab Log</h1>
            <p className="brand-sub">ETS2 Smooth Drive Tracker & Trip Reports</p>
          </div>
        </button>

        {selectedTripId && (
          <button type="button" className="btn" onClick={() => navigateTo(null)}>
            All Trips
          </button>
        )}
      </header>

      {error && (
        <div className="empty-state">
          <h3>{error}</h3>
          <button type="button" className="btn" onClick={() => navigateTo(null)} style={{ marginTop: 12 }}>
            Back Home
          </button>
        </div>
      )}

      {!error && loading && (
        <div className="empty-state">
          <p>Loading telemetry log...</p>
        </div>
      )}

      {!error && !loading && selectedTripId && tripDetail && (
        <TripReport
          trip={tripDetail.trip}
          comparison={tripDetail.comparison}
          onBack={() => navigateTo(null)}
        />
      )}

      {!error && !loading && !selectedTripId && (
        <>
          <section className="stats-grid">
            <div className="stat-tile">
              <div className="stat-label">
                <span>Avg Smooth Drive</span>
                {latestDelta && <span className={`delta-pill ${latestDelta.cls} mono`}>{latestDelta.text}</span>}
              </div>
              <div className="stat-value mono">
                {stats?.avg_smooth_drive !== null && stats?.avg_smooth_drive !== undefined
                  ? `${stats.avg_smooth_drive}%`
                  : '—'}
              </div>
              <div className="stat-sub">Overall career average</div>
            </div>

            <div className="stat-tile">
              <div className="stat-label">Last 14 Days Avg</div>
              <div className="stat-value mono">
                {stats?.avg_last_14_days !== null && stats?.avg_last_14_days !== undefined
                  ? `${stats.avg_last_14_days}%`
                  : '—'}
              </div>
              <div className="stat-sub">Recent driving consistency</div>
            </div>

            <div className="stat-tile">
              <div className="stat-label">Total Trips</div>
              <div className="stat-value mono">{stats?.total_trips ?? 0}</div>
              <div className="stat-sub">
                Distance: <span className="mono">{stats?.total_distance_km ?? 0} km</span>
              </div>
            </div>

            <div className="stat-tile">
              <div className="stat-label">Best Clean Streak</div>
              <div className="stat-value">
                {stats?.best_clean_streak_seconds
                  ? formatDuration(stats.best_clean_streak_seconds)
                  : '—'}
              </div>
              <div className="stat-sub">
                Best Score: <span className="mono">{stats?.best_score ?? '—'}%</span>
              </div>
            </div>
          </section>

          <div className="section-head">
            <h2 className="section-title">Trip Log</h2>
            <span className="section-count">{trips.length} trips recorded</span>
          </div>

          {trips.length === 0 ? (
            <div className="empty-state">
              <h3>No Trips Recorded Yet</h3>
              <p>Start the desktop tracker and fire up your truck in ETS2. Your report will appear here when you shut off the engine.</p>
            </div>
          ) : (
            <div className="trips-grid">
              {trips.map((trip) => (
                <TripCard key={trip.id} trip={trip} onSelect={(id) => navigateTo(id)} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
