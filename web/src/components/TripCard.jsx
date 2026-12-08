import React from 'react';
import {
  DEDUCTION_META,
  formatDate,
  formatDuration,
  getScoreTone,
  getToneColor
} from '../utils/format.js';

export function TripCard({ trip, onSelect }) {
  const tone = getScoreTone(trip.final_score);
  const barColor = getToneColor(tone);
  const worstLabel = trip.worst_moment
    ? `${DEDUCTION_META[trip.worst_moment.type]?.label || trip.worst_moment.type} (${trip.worst_moment.minute}m)`
    : '100% Clean Drive';

  return (
    <button type="button" className="trip-card" onClick={() => onSelect(trip.id)}>
      <div className="trip-card-top">
        <div>
          <div className="trip-route">
            <span>{trip.source_city}</span>
            <span className="route-arrow">→</span>
            <span>{trip.destination_city}</span>
          </div>
          <div className="trip-truck">
            {trip.truck_name}
            {trip.cargo ? ` · ${trip.cargo}` : ''}
          </div>
        </div>
        <div className={`score-badge tone-${tone} mono`}>{trip.final_score.toFixed(1)}%</div>
      </div>

      <div className="score-bar-track">
        <div
          className="score-bar-fill"
          style={{ width: `${Math.max(4, Math.min(100, trip.final_score))}%`, background: barColor }}
        />
      </div>

      <div className="trip-highlight">
        <span>Clean Streak: {formatDuration(trip.longest_clean_streak_seconds)}</span>
        <span>{worstLabel}</span>
      </div>

      <div className="trip-meta">
        <span className="mono">{trip.distance_km.toLocaleString('en-US')} km</span>
        <span>{formatDuration(trip.duration_seconds)}</span>
        <span>{formatDate(trip.created_at)}</span>
      </div>
    </button>
  );
}
