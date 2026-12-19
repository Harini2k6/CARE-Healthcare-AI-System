import { fmt } from '../../lib/format.js';

/*
 * One small doughnut per evaluation metric: the filled arc is the metric's value out of 1.0.
 * Metrics are not parts of one whole, so each gets its own ring. The label and the number are
 * always shown as text; the ring is a visual aid only. Values come from the backend as given.
 */

/** Ring colours from the Lavender Clay palette (Stitch's Metric Breakdown legend first). */
export const METRIC_COLORS = {
  accuracy: '#6233BA',   // primary
  precision: '#D9468F',  // accent
  recall: '#B45309',     // warning
  f1: '#2E7D32',         // success
  f2: '#7B4FD4',         // primary-container
  roc_auc: '#66558B',    // secondary
};

export function MetricDonut({ label, value, color = '#6233BA', size = 76, digits = 3 }) {
  const ok = typeof value === 'number' && Number.isFinite(value);
  const v = ok ? Math.min(1, Math.max(0, value)) : 0;
  const stroke = Math.max(7, Math.round(size * 0.13));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <figure className="clay-subcard bg-light-surface-container-low rounded-md p-2.5 flex flex-col items-center text-center gap-1.5 min-w-0 m-0"
      data-metric-donut={label}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img"
        aria-label={ok ? `${label}: ${fmt(value, digits)} out of 1.0` : `${label}: not available`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#E7DCF7" strokeWidth={stroke} />
        {ok && v > 0 && (
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap={v < 1 ? 'round' : 'butt'}
            strokeDasharray={`${c * v} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
        )}
        <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle"
          className="font-headline tabular-nums" fontSize={Math.round(size * 0.2)} fontWeight="700" fill="#231942">
          {ok ? fmt(value, digits) : '—'}
        </text>
      </svg>
      <figcaption className="font-body text-label-sm text-light-on-surface-variant leading-tight">{label}</figcaption>
    </figure>
  );
}

/** A row of metric doughnuts. metrics: [{ key, label }], values: { key: number }. */
export function MetricDonutGrid({ metrics, values, size, className = 'grid grid-cols-3 sm:grid-cols-6 gap-2.5' }) {
  return (
    <div className={className}>
      {metrics.map((m) => (
        <MetricDonut key={m.key} label={m.label} value={values?.[m.key]} color={METRIC_COLORS[m.key]} size={size} />
      ))}
    </div>
  );
}
