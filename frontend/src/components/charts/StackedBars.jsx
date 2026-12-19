import { fmt, int } from '../../lib/format.js';

/**
 * 100% stacked horizontal bars, e.g. class balance in the train and test splits.
 * rows: [{ label, total, segments: [{ label, value, color }] }]
 */
export default function StackedBars({ rows, title }) {
  return (
    <div className="flex flex-col gap-4 w-full" role="img" aria-label={title}>
      {rows.map((row) => (
        <div key={row.label} className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-2">
            <span className="font-headline text-label-lg text-light-on-surface">{row.label}</span>
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">n = {int(row.total)}</span>
          </div>
          <div className="flex w-full h-7 rounded-full overflow-hidden clay-inset bg-light-surface-container-low">
            {row.segments.map((s) => (
              <div key={s.label} className="h-full flex items-center justify-center min-w-0" style={{ width: `${(s.value / row.total) * 100}%`, background: s.color }}
                title={`${s.label}: ${int(s.value)} (${fmt((s.value / row.total) * 100, 1)}%)`}>
                <span className="font-mono text-mono-sm text-white tabular-nums truncate px-1">{fmt((s.value / row.total) * 100, 1)}%</span>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {row.segments.map((s) => (
              <span key={s.label} className="inline-flex items-center gap-1.5 font-body text-body-sm text-light-on-surface-variant">
                <span className="w-2.5 h-2.5 rounded-full" style={{ background: s.color }} />
                {s.label}: <span className="font-mono tabular-nums">{int(s.value)}</span>
              </span>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
