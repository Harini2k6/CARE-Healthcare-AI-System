import { useState } from 'react';

/**
 * Vertical grouped bar chart.
 * groups: [{ key, label }]               e.g. the six metrics
 * series: [{ key, label, color, dashed?, values: { [groupKey]: number|null } }]
 * Values are drawn as given; yMax defaults to 1 (metrics are 0–1).
 */
export default function GroupedBarChart({ groups, series, yMax = 1, format = (v) => v.toFixed(3), yTicks, title, height = 300 }) {
  const [hidden, setHidden] = useState(() => new Set());
  const [hover, setHover] = useState(null);
  const shown = series.filter((s) => !hidden.has(s.key));
  const W = 760;
  const H = height;
  const pad = { l: 42, r: 10, t: 14, b: 40 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const groupW = plotW / groups.length;
  const barW = Math.min(22, (groupW * 0.8) / Math.max(shown.length, 1));
  const ticks = yTicks ?? [0, 0.25, 0.5, 0.75, 1].map((t) => t * yMax);
  const y = (v) => pad.t + plotH - (v / yMax) * plotH;

  const toggle = (key) => setHidden((h) => {
    const next = new Set(h);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  });

  return (
    <figure className="w-full flex flex-col gap-3">
      <div className="relative w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[520px] h-auto" role="img" aria-label={title}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#E7DCF7" strokeWidth="1" />
              <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fill="#554B6E" style={{ font: '500 11px "Source Code Pro"' }}>{format(t, true)}</text>
            </g>
          ))}
          {groups.map((g, gi) => {
            const x0 = pad.l + gi * groupW + (groupW - barW * shown.length) / 2;
            return (
              <g key={g.key}>
                {shown.map((s, si) => {
                  const v = s.values[g.key];
                  if (v === null || v === undefined) return null;
                  const x = x0 + si * barW;
                  const isHover = hover && hover.g === g.key && hover.s === s.key;
                  return (
                    <rect key={s.key} x={x + 1} y={y(Math.max(v, 0))} width={barW - 2} height={Math.max(plotH - (y(Math.max(v, 0)) - pad.t), 0.5)}
                      rx="3" fill={s.color} fillOpacity={s.dashed ? 0.35 : isHover ? 1 : 0.88}
                      stroke={s.dashed ? s.color : 'none'} strokeDasharray={s.dashed ? '4 2' : undefined} strokeWidth="1.5"
                      onMouseEnter={() => setHover({ g: g.key, s: s.key, v, x: x + barW / 2, y: y(v) })} onMouseLeave={() => setHover(null)}>
                      <title>{`${s.label} · ${g.label}: ${format(v)}`}</title>
                    </rect>
                  );
                })}
                <text x={pad.l + gi * groupW + groupW / 2} y={H - pad.b + 18} textAnchor="middle" fill="#231942" style={{ font: '700 12px "Plus Jakarta Sans"' }}>{g.label}</text>
              </g>
            );
          })}
          {hover && (
            <g pointerEvents="none">
              <rect x={Math.min(Math.max(hover.x - 34, pad.l), W - 70)} y={Math.max(hover.y - 26, 0)} width="68" height="20" rx="6" fill="#231942" />
              <text x={Math.min(Math.max(hover.x, pad.l + 34), W - 36)} y={Math.max(hover.y - 12, 14)} textAnchor="middle" fill="#fff" style={{ font: '600 11px "Source Code Pro"' }}>{format(hover.v)}</text>
            </g>
          )}
        </svg>
      </div>
      <figcaption className="flex flex-wrap gap-2">
        {series.map((s) => {
          const off = hidden.has(s.key);
          return (
            <button key={s.key} type="button" onClick={() => toggle(s.key)} aria-pressed={!off}
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-body text-body-sm border transition-opacity ${off ? 'opacity-40 border-light-outline-variant' : 'border-transparent bg-light-surface-container-low'}`}>
              <span className="w-3 h-3 rounded-sm" style={{ background: s.color, opacity: s.dashed ? 0.45 : 1, outline: s.dashed ? `1.5px dashed ${s.color}` : 'none' }} />
              {s.label}
            </button>
          );
        })}
        <span className="font-body text-body-sm text-light-on-surface-variant self-center">Tap a legend item to hide or show it.</span>
      </figcaption>
    </figure>
  );
}
