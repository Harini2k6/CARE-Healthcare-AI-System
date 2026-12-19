import { METRICS, fmt, int, modelColor } from '../../lib/format.js';

/**
 * Table of the six saved test metrics. rows: [{ key, label, results, dashed?, note? }] where
 * results is an API *_results object. The best value per column is highlighted (display only).
 */
export default function MetricsTable({ rows, showCounts = true, caption }) {
  const best = Object.fromEntries(METRICS.map((m) => [m.key, Math.max(...rows.map((r) => r.results?.[m.key] ?? -Infinity))]));
  return (
    <div className="relative w-full overflow-x-auto clay-inset bg-light-surface-container-low rounded-xl">
      <table className="w-full min-w-[720px] text-left">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="border-b border-light-outline-variant">
            <th scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant">Model</th>
            <th scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant text-right">Threshold</th>
            {METRICS.map((m) => <th key={m.key} scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant text-right">{m.label}</th>)}
            {showCounts && <th scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant text-right">TP / FP / FN / TN</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-light-outline-variant/50 last:border-0">
              <th scope="row" className="px-3 py-2.5 font-body text-body-md text-light-on-surface font-normal">
                <span className="inline-flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: modelColor(r.key), outline: r.dashed ? `1.5px dashed ${modelColor(r.key)}` : 'none', outlineOffset: 1 }} />
                  <span>{r.label}</span>
                  {r.badge}
                </span>
                {r.note && <span className="block font-body text-body-sm text-light-on-surface-variant">{r.note}</span>}
              </th>
              <td className="px-3 py-2.5 font-mono text-mono-sm text-right tabular-nums text-light-on-surface-variant">{fmt(r.results?.threshold, 3)}</td>
              {METRICS.map((m) => {
                const v = r.results?.[m.key];
                const isBest = v !== undefined && v === best[m.key];
                return (
                  <td key={m.key} className={`px-3 py-2.5 font-mono text-mono-sm text-right tabular-nums ${isBest ? 'text-light-primary font-bold' : 'text-light-on-surface'}`}>
                    {fmt(v, 3)}{isBest && <span className="sr-only"> (best)</span>}
                  </td>
                );
              })}
              {showCounts && (
                <td className="px-3 py-2.5 font-mono text-mono-sm text-right tabular-nums text-light-on-surface-variant whitespace-nowrap">
                  {r.results?.confusion_matrix ? `${int(r.results.confusion_matrix.tp)} / ${int(r.results.confusion_matrix.fp)} / ${int(r.results.confusion_matrix.fn)} / ${int(r.results.confusion_matrix.tn)}` : '—'}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="px-3 py-2 font-body text-body-sm text-light-on-surface-variant">Bold purple = highest value in the column. All values are saved held-out test-set results from the backend.</p>
    </div>
  );
}
