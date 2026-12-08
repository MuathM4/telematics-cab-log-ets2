export const DEDUCTION_META = {
  harsh_braking: {
    label: 'Hard Braking',
    color: '#f43f5e'
  },
  sharp_cornering: {
    label: 'Sharp Turn',
    color: '#f59e0b'
  },
  speeding: {
    label: 'Speeding',
    color: '#38bdf8'
  },
  impact: {
    label: 'Bump / Impact',
    color: '#e11d48'
  }
};

export function getScoreTone(score) {
  if (score >= 95) return 'emerald';
  if (score >= 80) return 'amber';
  return 'rose';
}

export function getToneColor(tone) {
  if (tone === 'emerald') return '#10b981';
  if (tone === 'amber') return '#f59e0b';
  return '#f43f5e';
}

export function formatDuration(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  if (hrs > 0) {
    return `${hrs}h ${mins}m`;
  }
  return `${Math.max(1, mins)}m`;
}

export function formatDate(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  }).format(date);
}

export function formatDelta(delta) {
  if (delta === null || delta === undefined) return null;
  const rounded = Math.round(delta * 10) / 10;
  if (rounded > 0) return { text: `+${rounded}%`, cls: 'delta-up' };
  if (rounded < 0) return { text: `${rounded}%`, cls: 'delta-down' };
  return { text: '0.0%', cls: 'delta-flat' };
}
