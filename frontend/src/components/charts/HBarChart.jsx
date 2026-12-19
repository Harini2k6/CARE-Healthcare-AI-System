/**
 * Horizontal bars, one row per item; each row may carry several bars (e.g. operating vs 0.50).
 * rows: [{ key, label, color, bars: [{ key, label, value, display }] }]
 * barStyles: { [barKey]: { opacity, dashed } }, max: scale maximum.
 */
export default function HBarChart({ rows, max, barStyles = {}, legend = [], title }) {
  const scale = max || Math.max(1, ...rows.flatMap((r) => r.bars.map((b) => b.value ?? 0)));
  return (
    <div className="flex flex-col gap-3 w-full" role="img" aria-label={title}>
      {legend.length > 0 && (
        <div className="flex flex-wrap gap-3">
          {legend.map((l) => (
            <span key={l.key} className="inline-flex items-center gap-1.5 font-body text-body-sm text-light-on-surface-variant">
              <span className="w-4 h-2.5 rounded-sm bg-light-on-surface-variant" style={{ opacity: barStyles[l.key]?.opacity ?? 1 }} />
              {l.label}
            </span>
          ))}
        </div>
      )}
      {rows.map((r) => (
        <div key={r.key} className="grid grid-cols-1 sm:grid-cols-[150px_1fr] gap-1 sm:gap-3 items-center">
          <span className="font-body text-body-md text-light-on-surface truncate" title={r.label}>{r.label}</span>
          <div className="flex flex-col gap-1">
            {r.bars.map((b) => (
              <div key={b.key} className="flex items-center gap-2">
                <div className="flex-1 h-4 rounded-full bg-light-surface-container overflow-hidden">
                  <div className="h-full rounded-full" title={`${r.label} · ${b.label}: ${b.display}`}
                    style={{ width: `${b.value === null || b.value === undefined ? 0 : Math.max((b.value / scale) * 100, b.value > 0 ? 1.5 : 0)}%`, background: r.color, opacity: barStyles[b.key]?.opacity ?? 1 }} />
                </div>
                <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums w-24 text-right shrink-0">{b.display}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
