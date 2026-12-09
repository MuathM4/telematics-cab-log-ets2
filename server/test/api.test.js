import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { createDatabase } from '../src/db.js';
import { createApp } from '../src/app.js';

async function startTestServer(options = {}) {
  const db = createDatabase(':memory:');
  const app = createApp({ db, ...options });
  const server = http.createServer(app);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  return {
    baseUrl,
    close: () =>
      new Promise((resolve) => {
        server.close(() => {
          db.close();
          resolve();
        });
      })
  };
}

function makeSampleTrip(overrides = {}) {
  return {
    truck_name: 'Scania S730',
    source_city: 'Berlin',
    destination_city: 'Milano',
    cargo: 'Medical Equipment',
    distance_km: 1042.5,
    duration_seconds: 3120,
    final_score: 94.5,
    longest_clean_streak_seconds: 1860,
    longest_clean_streak_km: 612.4,
    worst_moment: {
      minute: 34,
      type: 'harsh_braking',
      deduction: 3.5,
      detail: '84 km/h -> 28 km/h'
    },
    deductions: {
      harsh_braking: { count: 1, points: 3.5 },
      sharp_cornering: { count: 1, points: 2.0 },
      speeding: { count: 0, points: 0 },
      impact: { count: 0, points: 0 }
    },
    timeline: [
      { minute: 0, score: 100, speed_kmh: 0 },
      { minute: 15, score: 98, speed_kmh: 82 },
      { minute: 34, score: 94.5, speed_kmh: 28 },
      { minute: 52, score: 94.5, speed_kmh: 0 }
    ],
    events: [
      {
        minute: 15,
        second: 900,
        type: 'sharp_cornering',
        deduction: 2.0,
        speed_kmh: 78,
        value: 0.42,
        detail: '0.42 G lateral'
      },
      {
        minute: 34,
        second: 2040,
        type: 'harsh_braking',
        deduction: 3.5,
        speed_kmh: 84,
        value: 0.58,
        detail: '84 km/h -> 28 km/h'
      }
    ],
    ...overrides
  };
}

test('GET /api/trips returns empty stats initially', async () => {
  const srv = await startTestServer();
  try {
    const res = await fetch(`${srv.baseUrl}/api/trips`);
    assert.equal(res.status, 200);
    const data = await res.json();
    assert.equal(data.stats.total_trips, 0);
    assert.equal(data.stats.avg_smooth_drive, null);
    assert.deepEqual(data.trips, []);
  } finally {
    await srv.close();
  }
});

test('POST /api/trips validates payload and computes 14-day comparison', async () => {
  const srv = await startTestServer();
  try {
    const badRes = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ truck_name: '' })
    });
    assert.equal(badRes.status, 400);

    const now = Date.now();
    const olderDate = new Date(now - 3 * 24 * 60 * 60 * 1000).toISOString();
    const todayDate = new Date(now).toISOString();

    const r1 = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeSampleTrip({ created_at: olderDate, final_score: 90.0 }))
    });
    assert.equal(r1.status, 201);

    const r2 = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeSampleTrip({ created_at: todayDate, final_score: 96.0 }))
    });
    assert.equal(r2.status, 201);
    const { trip: createdTrip } = await r2.json();

    // Short trip (< 5 min) should be stored but excluded from avg calculations
    const rShort = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeSampleTrip({ created_at: todayDate, duration_seconds: 120, final_score: 50.0 }))
    });
    assert.equal(rShort.status, 201);

    const listRes = await fetch(`${srv.baseUrl}/api/trips`);
    const listData = await listRes.json();
    assert.equal(listData.stats.total_trips, 3);
    assert.equal(listData.stats.avg_smooth_drive, 93.0);
    assert.equal(listData.stats.avg_last_14_days, 93.0);
    assert.equal(listData.stats.latest_delta_vs_14_days, 6.0);

    const detailRes = await fetch(`${srv.baseUrl}/api/trips/${createdTrip.id}`);
    assert.equal(detailRes.status, 200);
    const detailData = await detailRes.json();
    assert.equal(detailData.comparison.eligible_for_avg, true);
    assert.equal(detailData.comparison.avg_prior_14_days, 90.0);
    assert.equal(detailData.comparison.delta_vs_14_days, 6.0);
  } finally {
    await srv.close();
  }
});

test('Write endpoints enforce optional API key', async () => {
  const srv = await startTestServer({ apiKey: 'secret-cab-key' });
  try {
    const unauth = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeSampleTrip())
    });
    assert.equal(unauth.status, 401);

    const auth = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': 'secret-cab-key'
      },
      body: JSON.stringify(makeSampleTrip({ id: 'fixed-trip-id' }))
    });
    assert.equal(auth.status, 201);

    // Duplicate ID should not crash with 500
    const dup = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': 'secret-cab-key'
      },
      body: JSON.stringify(makeSampleTrip({ id: 'fixed-trip-id' }))
    });
    assert.equal(dup.status, 201);

    // Malformed JSON returns 400 without stack trace
    const badJson = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-api-key': 'secret-cab-key'
      },
      body: '{not-valid-json'
    });
    assert.equal(badJson.status, 400);
  } finally {
    await srv.close();
  }
});

test('Public bind without API key blocks writes cleanly', async () => {
  const srv = await startTestServer({ apiKey: '', requireKeyAlways: true });
  try {
    const res = await fetch(`${srv.baseUrl}/api/trips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeSampleTrip())
    });
    assert.equal(res.status, 403);
  } finally {
    await srv.close();
  }
});
