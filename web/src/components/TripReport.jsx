import React, { useState } from 'react';
import {
  DEDUCTION_META,
  formatDate,
  formatDelta,
  formatDuration,
  getScoreTone
} from '../utils/format.js';
import { TimelineChart } from './TimelineChart.jsx';

export function TripReport({ trip, comparison, onBack }) {
  const [copied, setCopied] = useState(false);
  const tone = getScoreTone(trip.final_score);
  const delta14 = formatDelta(comparison?.delta_vs_14_days);

  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const deductionEntries = Object.entries(DEDUCTION_META).map(([key, meta]) => {
    const stat = trip.deductions?.[key] || { count: 0, points: 0 };
    return { key, ...meta, ...stat };
  });

  const maxPoints = Math.max(1, ...deductionEntries.map((d) => d.points));

  return (
    <div>
      <div className="report-hero">
        <div>
          <h2 className="report-title">
            <span>{trip.source_city}</span>
            <span className="route-arrow">→</span>
            <span>{trip.destination_city}</span>
          </h2>
          <div className="report-sub">
            <span>{trip.truck_name}</span>
            {trip.cargo && <span>Cargo: {trip.cargo}</span>}
            <span className="mono">{trip.distance_km.toLocaleString('en-US')} km</span>
            <span>{formatDuration(trip.duration_seconds)}</span>
            <span>{formatDate(trip.created_at)}</span>
          </div>
        </div>

        <div className="report-score-box">
          <div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: 4 }}>
              Smooth Score
            </div>
            <div className={`report-score-big mono score-badge tone-${tone}`}>
              {trip.final_score.toFixed(1)}%
            </div>
          </div>
          <button type="button" className="btn btn-accent" onClick={handleCopyLink}>
            {copied ? 'Link Copied' : 'Copy Trip Link'}
          </button>
        </div>
      </div>

      <div className="pilot-grid">
        <div className="pilot-card">
          <div className="pilot-label">Longest Clean Streak</div>
          <div className="pilot-main">{formatDuration(trip.longest_clean_streak_seconds)}</div>
          <div className="pilot-note mono">
            {Number(trip.longest_clean_streak_km || 0).toFixed(1)} km with no events
          </div>
        </div>

        <div className="pilot-card">
          <div className="pilot-label">Worst Moment</div>
          {trip.worst_moment ? (
            <>
              <div className="pilot-main">
                Min {trip.worst_moment.minute} —{' '}
                {DEDUCTION_META[trip.worst_moment.type]?.label || trip.worst_moment.type}
              </div>
              <div className="pilot-note">
                <span className="mono">-{trip.worst_moment.deduction}%</span>
                {trip.worst_moment.detail ? ` · ${trip.worst_moment.detail}` : ''}
              </div>
            </>
          ) : (
            <>
              <div className="pilot-main" style={{ color: 'var(--emerald)' }}>
                No Events Noted
              </div>
              <div className="pilot-note">100% smooth trip from start to finish</div>
            </>
          )}
        </div>

        <div className="pilot-card">
          <div className="pilot-label">Last 14 Days Comparison</div>
          {comparison?.eligible_for_avg === false ? (
            <>
              <div className="pilot-main">Short Session</div>
              <div className="pilot-note">
                Trips under 5m are excluded from averages
              </div>
            </>
          ) : delta14 ? (
            <>
              <div className="pilot-main" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span className={`delta-pill ${delta14.cls} mono`}>{delta14.text}</span>
                <span>vs Avg ({comparison.avg_prior_14_days}%)</span>
              </div>
              <div className="pilot-note">
                Based on {comparison.prior_14_days_count} prior trips in the last 14 days
              </div>
            </>
          ) : (
            <>
              <div className="pilot-main">First Baseline</div>
              <div className="pilot-note">
                Overall Avg: <span className="mono">{comparison?.avg_smooth_drive}%</span>
              </div>
            </>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="panel-title">
          <span>Trip Timeline</span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Hover over the chart to inspect speed and score
          </span>
        </div>
        <TimelineChart
          timeline={trip.timeline}
          events={trip.events}
          finalScore={trip.final_score}
        />
      </div>

      <div className="two-col">
        <div className="panel">
          <h3 className="panel-title">Noted Events Summary</h3>
          {deductionEntries.map((item) => (
            <div className="deduction-row" key={item.key}>
              <div className="deduction-head">
                <span>{item.label}</span>
                <span className="mono" style={{ color: 'var(--text-muted)' }}>
                  {item.count}x · -{item.points.toFixed(1)}%
                </span>
              </div>
              <div className="score-bar-track">
                <div
                  className="score-bar-fill"
                  style={{
                    width: item.points > 0 ? `${Math.max(6, (item.points / maxPoints) * 100)}%` : '0%',
                    background: item.color
                  }}
                />
              </div>
            </div>
          ))}
        </div>

        <div className="panel">
          <h3 className="panel-title">
            <span>Event Log</span>
            <span className="section-count mono">{trip.events?.length || 0}</span>
          </h3>
          {trip.events && trip.events.length > 0 ? (
            <div className="event-list">
              {trip.events.map((ev, idx) => {
                const meta = DEDUCTION_META[ev.type] || { label: ev.type, color: '#f43f5e' };
                return (
                  <div className="event-item" key={`${ev.second}-${idx}`}>
                    <div className="event-left">
                      <span className="event-dot" style={{ background: meta.color }} />
                      <div>
                        <div style={{ fontWeight: 600 }}>
                          Min {ev.minute} — {meta.label}
                        </div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>
                          {ev.detail || `Speed ${Math.round(ev.speed_kmh || 0)} km/h`}
                        </div>
                      </div>
                    </div>
                    <span className="mono" style={{ color: meta.color, fontWeight: 600 }}>
                      -{Number(ev.deduction).toFixed(1)}%
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ color: 'var(--text-dim)', fontSize: '0.9rem', padding: '16px 0' }}>
              No rough driving events recorded on this trip.
            </div>
          )}
        </div>
      </div>

      <button type="button" className="btn" onClick={onBack}>
        ← Back to Trips
      </button>
    </div>
  );
}
