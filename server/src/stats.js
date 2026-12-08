const FOURTEEN_DAYS_MS = 14 * 24 * 60 * 60 * 1000;
export const MIN_AVG_DURATION_SECONDS = 300; // 5 minutes minimum for average calculations

function round1(value) {
  return Math.round(value * 10) / 10;
}

export function hydrateTripRow(row, { includeSeries = true } = {}) {
  if (!row) return null;
  const base = {
    id: row.id,
    created_at: row.created_at,
    truck_name: row.truck_name,
    source_city: row.source_city,
    destination_city: row.destination_city,
    cargo: row.cargo,
    distance_km: round1(Number(row.distance_km)),
    duration_seconds: Number(row.duration_seconds),
    final_score: round1(Number(row.final_score)),
    longest_clean_streak_seconds: Number(row.longest_clean_streak_seconds),
    longest_clean_streak_km: round1(Number(row.longest_clean_streak_km)),
    worst_moment: row.worst_moment_type
      ? {
          minute: Number(row.worst_moment_minute),
          type: row.worst_moment_type,
          deduction: round1(Number(row.worst_moment_deduction)),
          detail: row.worst_moment_detail || ''
        }
      : null,
    deductions: JSON.parse(row.deductions_json)
  };

  if (includeSeries) {
    base.timeline = JSON.parse(row.timeline_json);
    base.events = JSON.parse(row.events_json);
  }
  return base;
}

export function computeGlobalStats(trips, nowMs = Date.now()) {
  if (!trips.length) {
    return {
      total_trips: 0,
      total_distance_km: 0,
      avg_smooth_drive: null,
      avg_last_14_days: null,
      latest_delta_vs_14_days: null,
      best_score: null,
      best_clean_streak_seconds: 0
    };
  }

  const totalTrips = trips.length;
  const totalDistance = trips.reduce((sum, t) => sum + Number(t.distance_km || 0), 0);

  // Only trips >= 5 minutes count toward Avg Smooth Drive and 14-day comparisons
  const eligible = trips.filter((t) => Number(t.duration_seconds) >= MIN_AVG_DURATION_SECONDS);
  if (!eligible.length) {
    return {
      total_trips: totalTrips,
      total_distance_km: round1(totalDistance),
      avg_smooth_drive: null,
      avg_last_14_days: null,
      latest_delta_vs_14_days: null,
      best_score: round1(Math.max(...trips.map((t) => Number(t.final_score)))),
      best_clean_streak_seconds: Math.max(...trips.map((t) => Number(t.longest_clean_streak_seconds || 0)))
    };
  }

  const cutoffMs = nowMs - FOURTEEN_DAYS_MS;
  const avgAll = eligible.reduce((sum, t) => sum + Number(t.final_score), 0) / eligible.length;

  const recentEligible = eligible.filter((t) => {
    const ms = Date.parse(t.created_at);
    return Number.isFinite(ms) && ms >= cutoffMs;
  });

  const avgLast14 = recentEligible.length
    ? recentEligible.reduce((sum, t) => sum + Number(t.final_score), 0) / recentEligible.length
    : null;

  const latest = eligible[0];
  const priorRecent = recentEligible.filter((t) => t.id !== latest.id);
  const baseline = priorRecent.length
    ? priorRecent.reduce((sum, t) => sum + Number(t.final_score), 0) / priorRecent.length
    : avgLast14;

  const latestDelta = baseline !== null ? round1(Number(latest.final_score) - baseline) : null;

  return {
    total_trips: totalTrips,
    total_distance_km: round1(totalDistance),
    avg_smooth_drive: round1(avgAll),
    avg_last_14_days: avgLast14 !== null ? round1(avgLast14) : null,
    latest_delta_vs_14_days: latestDelta,
    best_score: round1(Math.max(...eligible.map((t) => Number(t.final_score)))),
    best_clean_streak_seconds: Math.max(...trips.map((t) => Number(t.longest_clean_streak_seconds || 0)))
  };
}

export function computeTripComparison(trip, allTrips) {
  const eligible = allTrips.filter((t) => Number(t.duration_seconds) >= MIN_AVG_DURATION_SECONDS);
  const avgOverall = eligible.length
    ? round1(eligible.reduce((sum, t) => sum + Number(t.final_score), 0) / eligible.length)
    : null;

  if (Number(trip.duration_seconds) < MIN_AVG_DURATION_SECONDS) {
    return {
      eligible_for_avg: false,
      avg_smooth_drive: avgOverall,
      avg_prior_14_days: null,
      prior_14_days_count: 0,
      delta_vs_14_days: null,
      delta_vs_overall: null
    };
  }

  const tripTimeMs = Date.parse(trip.created_at);
  const anchorMs = Number.isFinite(tripTimeMs) ? tripTimeMs : Date.now();
  const cutoffMs = anchorMs - FOURTEEN_DAYS_MS;

  const otherEligible = eligible.filter((t) => t.id !== trip.id);
  const windowTrips = otherEligible.filter((t) => {
    const ms = Date.parse(t.created_at);
    return Number.isFinite(ms) && ms >= cutoffMs && ms <= anchorMs;
  });

  const avgPrior14 = windowTrips.length
    ? round1(windowTrips.reduce((sum, t) => sum + Number(t.final_score), 0) / windowTrips.length)
    : null;

  const deltaVs14 = avgPrior14 !== null ? round1(Number(trip.final_score) - avgPrior14) : null;
  const deltaVsOverall = otherEligible.length
    ? round1(
        Number(trip.final_score) -
          otherEligible.reduce((sum, t) => sum + Number(t.final_score), 0) / otherEligible.length
      )
    : null;

  return {
    eligible_for_avg: true,
    avg_smooth_drive: avgOverall,
    avg_prior_14_days: avgPrior14,
    prior_14_days_count: windowTrips.length,
    delta_vs_14_days: deltaVs14,
    delta_vs_overall: deltaVsOverall
  };
}
