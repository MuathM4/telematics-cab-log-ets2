import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import express from 'express';
import cors from 'cors';
import { computeGlobalStats, computeTripComparison, hydrateTripRow } from './stats.js';

const DEDUCTION_TYPES = ['harsh_braking', 'sharp_cornering', 'speeding', 'impact'];

function sanitizeSlugPart(text) {
  return String(text || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 24);
}

function buildTripId(payload) {
  const datePart = new Date().toISOString().replace(/[-:TZ.]/g, '').slice(0, 12);
  const src = sanitizeSlugPart(payload.source_city) || 'origin';
  const dst = sanitizeSlugPart(payload.destination_city) || 'dest';
  const rand = crypto.randomBytes(2).toString('hex');
  return `${src}-to-${dst}-${datePart}-${rand}`;
}

function normalizeDeductions(raw) {
  const out = {};
  for (const key of DEDUCTION_TYPES) {
    const entry = raw?.[key] || {};
    out[key] = {
      count: Math.max(0, Math.min(10000, Math.round(Number(entry.count) || 0))),
      points: Math.round(Math.max(0, Math.min(100, Number(entry.points) || 0)) * 10) / 10
    };
  }
  return out;
}

function clampString(val, maxLen) {
  return String(val || '').trim().slice(0, maxLen);
}

function validateTripPayload(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    return 'Request body must be a JSON object.';
  }

  const requiredStrings = ['truck_name', 'source_city', 'destination_city'];
  for (const field of requiredStrings) {
    if (typeof body[field] !== 'string' || !body[field].trim()) {
      return `Field "${field}" must be a non-empty string.`;
    }
  }

  const distance = Number(body.distance_km);
  if (!Number.isFinite(distance) || distance < 0 || distance > 100000) {
    return 'Field "distance_km" must be a valid non-negative number.';
  }

  const duration = Number(body.duration_seconds);
  if (!Number.isFinite(duration) || duration < 0 || duration > 86400 * 7) {
    return 'Field "duration_seconds" must be a valid non-negative number.';
  }

  const score = Number(body.final_score);
  if (!Number.isFinite(score) || score < 0 || score > 100) {
    return 'Field "final_score" must be between 0 and 100.';
  }

  if (!Array.isArray(body.timeline) || body.timeline.length > 5000) {
    return 'Field "timeline" must be an array (max 5000 points).';
  }
  if (!Array.isArray(body.events) || body.events.length > 2000) {
    return 'Field "events" must be an array (max 2000 events).';
  }

  return null;
}

function safeCompareKey(provided, expected) {
  const a = Buffer.from(String(provided || ''), 'utf8');
  const b = Buffer.from(String(expected || ''), 'utf8');
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

function createRateLimiter({ windowMs = 60_000, max = 30 } = {}) {
  const hits = new Map();
  return (req, res, next) => {
    const now = Date.now();
    const key = req.ip || 'local';
    const entry = hits.get(key);
    if (!entry || now > entry.resetAt) {
      hits.set(key, { count: 1, resetAt: now + windowMs });
      return next();
    }
    entry.count += 1;
    if (entry.count > max) {
      return res.status(429).json({ error: 'Too many requests.' });
    }
    return next();
  };
}

export function createApp({ db, apiKey = process.env.CAB_LOG_API_KEY || '', webDistDir = '' } = {}) {
  const app = express();
  app.disable('x-powered-by');

  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('X-Frame-Options', 'DENY');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader(
      'Content-Security-Policy',
      "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self';"
    );
    next();
  });

  app.use(cors({ origin: false }));
  app.use(express.json({ limit: '512kb' }));

  const writeLimiter = createRateLimiter({ windowMs: 60_000, max: 30 });

  const requireWriteAuth = (req, res, next) => {
    if (!apiKey) return next();
    const provided = req.get('x-api-key') || '';
    if (!safeCompareKey(provided, apiKey)) {
      return res.status(401).json({ error: 'Unauthorized.' });
    }
    return next();
  };

  app.get('/api/health', (_req, res) => {
    res.json({ ok: true, service: 'telematics-cab-log' });
  });

  app.get('/api/trips', (_req, res) => {
    const rows = db.prepare('SELECT * FROM trips ORDER BY created_at DESC').all();
    const trips = rows.map((row) => hydrateTripRow(row, { includeSeries: false }));
    const stats = computeGlobalStats(trips);
    res.json({ stats, trips });
  });

  app.get('/api/trips/:id', (req, res) => {
    const id = clampString(req.params.id, 120);
    const row = db.prepare('SELECT * FROM trips WHERE id = ?').get(id);
    if (!row) {
      return res.status(404).json({ error: 'Trip not found.' });
    }
    const allRows = db.prepare('SELECT * FROM trips ORDER BY created_at DESC').all();
    const allTrips = allRows.map((r) => hydrateTripRow(r, { includeSeries: false }));
    const trip = hydrateTripRow(row, { includeSeries: true });
    const comparison = computeTripComparison(trip, allTrips);
    return res.json({ trip, comparison });
  });

  app.post('/api/trips', writeLimiter, requireWriteAuth, (req, res) => {
    const error = validateTripPayload(req.body);
    if (error) {
      return res.status(400).json({ error });
    }

    const rawId = typeof req.body.id === 'string' && req.body.id.trim()
      ? sanitizeSlugPart(req.body.id.trim())
      : '';
    const id = rawId || buildTripId(req.body);

    const createdAt = typeof req.body.created_at === 'string' && !Number.isNaN(Date.parse(req.body.created_at))
      ? new Date(req.body.created_at).toISOString()
      : new Date().toISOString();

    const worst = req.body.worst_moment && typeof req.body.worst_moment === 'object'
      ? req.body.worst_moment
      : null;

    const deductions = normalizeDeductions(req.body.deductions);

    const insert = db.prepare(`
      INSERT INTO trips (
        id, created_at, truck_name, source_city, destination_city, cargo,
        distance_km, duration_seconds, final_score,
        longest_clean_streak_seconds, longest_clean_streak_km,
        worst_moment_minute, worst_moment_type, worst_moment_deduction, worst_moment_detail,
        deductions_json, timeline_json, events_json, is_demo
      ) VALUES (
        ?, ?, ?, ?, ?, ?,
        ?, ?, ?,
        ?, ?,
        ?, ?, ?, ?,
        ?, ?, ?, ?
      )
    `);

    insert.run(
      id,
      createdAt,
      clampString(req.body.truck_name, 80),
      clampString(req.body.source_city, 80),
      clampString(req.body.destination_city, 80),
      clampString(req.body.cargo, 80),
      Number(req.body.distance_km),
      Math.round(Number(req.body.duration_seconds)),
      Number(req.body.final_score),
      Math.round(Number(req.body.longest_clean_streak_seconds) || 0),
      Number(req.body.longest_clean_streak_km) || 0,
      worst ? Math.round(Number(worst.minute) || 0) : null,
      worst?.type ? clampString(worst.type, 40) : null,
      worst ? Number(worst.deduction) || 0 : null,
      worst?.detail ? clampString(worst.detail, 120) : null,
      JSON.stringify(deductions),
      JSON.stringify(req.body.timeline),
      JSON.stringify(req.body.events),
      0
    );

    const createdRow = db.prepare('SELECT * FROM trips WHERE id = ?').get(id);
    return res.status(201).json({ trip: hydrateTripRow(createdRow, { includeSeries: true }) });
  });

  app.delete('/api/trips/:id', writeLimiter, requireWriteAuth, (req, res) => {
    const id = clampString(req.params.id, 120);
    const result = db.prepare('DELETE FROM trips WHERE id = ?').run(id);
    if (result.changes === 0) {
      return res.status(404).json({ error: 'Trip not found.' });
    }
    return res.json({ deleted: true, id });
  });

  if (webDistDir && fs.existsSync(webDistDir)) {
    app.use(express.static(webDistDir));
    app.get(/^\/(?!api\/).*/, (_req, res) => {
      res.sendFile(path.join(webDistDir, 'index.html'));
    });
  }

  return app;
}
