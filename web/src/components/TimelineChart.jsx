import React, { useMemo, useState } from 'react';
import { DEDUCTION_META, getScoreTone, getToneColor } from '../utils/format.js';

export function TimelineChart({ timeline = [], events = [], finalScore = 100 }) {
  const [hoveredIdx, setHoveredIdx] = useState(null);

  const chartData = useMemo(() => {
    const width = 880;
    const height = 240;
    const padLeft = 44;
    const padRight = 18;
    const padTop = 18;
    const padBottom = 34;

    const points = timeline.length
      ? timeline
      : [
          { minute: 0, score: 100, speed_kmh: 0 },
          { minute: 1, score: finalScore, speed_kmh: 0 }
        ];

    const minMinute = points[0].minute;
    const maxMinute = Math.max(points[points.length - 1].minute, minMinute + 1);
    const minScore = Math.max(0, Math.min(80, Math.floor(Math.min(...points.map((p) => p.score)) / 10) * 10 - 5));

    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;

    const xOf = (minute) => padLeft + ((minute - minMinute) / (maxMinute - minMinute)) * plotW;
    const yOf = (score) => padTop + ((100 - score) / (100 - minScore)) * plotH;

    const coords = points.map((p, idx) => ({
      ...p,
      idx,
      x: xOf(p.minute),
      y: yOf(p.score)
    }));

    const linePath = coords
      .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(' ');

    const areaPath =
      `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(padTop + plotH).toFixed(1)} ` +
      `L ${coords[0].x.toFixed(1)} ${(padTop + plotH).toFixed(1)} Z`;

    const yTicks = [100, Math.round((100 + minScore) / 2), minScore];

    const plottedEvents = events.map((ev, idx) => {
      const nearest = coords.reduce((best, curr) =>
        Math.abs(curr.minute - ev.minute) < Math.abs(best.minute - ev.minute) ? curr : best
      );
      return {
        ...ev,
        idx,
        x: xOf(ev.minute),
        y: nearest.y
      };
    });

    return {
      width,
      height,
      padLeft,
      padTop,
      plotW,
      plotH,
      minMinute,
      maxMinute,
      yTicks,
      yOf,
      coords,
      linePath,
      areaPath,
      plottedEvents
    };
  }, [timeline, events, finalScore]);

  const toneColor = getToneColor(getScoreTone(finalScore));
  const activePoint =
    hoveredIdx !== null && chartData.coords[hoveredIdx]
      ? chartData.coords[hoveredIdx]
      : chartData.coords[chartData.coords.length - 1];

  const nearbyEvent = activePoint
    ? events.find((ev) => Math.abs(ev.minute - activePoint.minute) <= 0.5)
    : null;

  return (
    <div className="chart-wrap">
      <svg
        viewBox={`0 0 ${chartData.width} ${chartData.height}`}
        style={{ width: '100%', height: 'auto', display: 'block' }}
        onMouseLeave={() => setHoveredIdx(null)}
      >
        <defs>
          <linearGradient id="scoreAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={toneColor} stopOpacity="0.28" />
            <stop offset="100%" stopColor={toneColor} stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {chartData.yTicks.map((tick) => {
          const y = chartData.yOf(tick);
          return (
            <g key={tick}>
              <line
                x1={chartData.padLeft}
                x2={chartData.padLeft + chartData.plotW}
                y1={y}
                y2={y}
                stroke="rgba(255,255,255,0.07)"
                strokeDasharray="4 4"
              />
              <text
                x={chartData.padLeft - 8}
                y={y + 4}
                textAnchor="end"
                fill="#66758a"
                fontSize="11"
                fontFamily="JetBrains Mono, monospace"
              >
                {tick}%
              </text>
            </g>
          );
        })}

        <path d={chartData.areaPath} fill="url(#scoreAreaGrad)" />
        <path
          d={chartData.linePath}
          fill="none"
          stroke={toneColor}
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {chartData.plottedEvents.map((ev) => {
          const meta = DEDUCTION_META[ev.type] || { color: '#f43f5e' };
          return (
            <g key={`${ev.minute}-${ev.idx}`}>
              <circle cx={ev.x} cy={ev.y} r="5.5" fill="#0b0f14" stroke={meta.color} strokeWidth="2.2" />
            </g>
          );
        })}

        {activePoint && (
          <line
            x1={activePoint.x}
            x2={activePoint.x}
            y1={chartData.padTop}
            y2={chartData.padTop + chartData.plotH}
            stroke="rgba(255,255,255,0.22)"
            strokeDasharray="3 3"
          />
        )}

        {chartData.coords.map((pt, idx) => (
          <rect
            key={idx}
            x={pt.x - Math.max(6, chartData.plotW / chartData.coords.length / 2)}
            y={chartData.padTop}
            width={Math.max(12, chartData.plotW / chartData.coords.length)}
            height={chartData.plotH}
            fill="transparent"
            onMouseEnter={() => setHoveredIdx(idx)}
          />
        ))}

        <text
          x={chartData.padLeft}
          y={chartData.height - 8}
          fill="#66758a"
          fontSize="11"
          fontFamily="JetBrains Mono, monospace"
        >
          {Math.round(chartData.minMinute)}m
        </text>
        <text
          x={chartData.padLeft + chartData.plotW}
          y={chartData.height - 8}
          textAnchor="end"
          fill="#66758a"
          fontSize="11"
          fontFamily="JetBrains Mono, monospace"
        >
          {Math.round(chartData.maxMinute)}m
        </text>
      </svg>

      {activePoint && (
        <div className="chart-tooltip">
          <span>
            Minute <strong className="mono">{Math.round(activePoint.minute)}</strong>
          </span>
          <span>
            Smooth Score: <strong className="mono">{Number(activePoint.score).toFixed(1)}%</strong>
          </span>
          <span>
            Speed: <strong className="mono">{Math.round(activePoint.speed_kmh || 0)} km/h</strong>
          </span>
          {nearbyEvent && (
            <span style={{ color: DEDUCTION_META[nearbyEvent.type]?.color || '#f43f5e' }}>
              {(DEDUCTION_META[nearbyEvent.type]?.label || nearbyEvent.type)} (-{nearbyEvent.deduction}%)
            </span>
          )}
        </div>
      )}
    </div>
  );
}
