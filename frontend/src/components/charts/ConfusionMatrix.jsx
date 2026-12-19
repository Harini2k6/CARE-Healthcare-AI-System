import { int, pct } from '../../lib/format.js';

/**
 * 2×2 confusion matrix: rows = actual (no anemia, anemia), columns = predicted.
 * cm: { tn, fp, fn, tp } straight from the API. Row percentages are shown for reading only.
 */
export default function ConfusionMatrix({ cm, title, color = '#6233BA', subtitle }) {
  if (!cm) return null;
  const neg = cm.tn + cm.fp;
  const pos = cm.fn + cm.tp;
  const max = Math.max(cm.tn, cm.fp, cm.fn, cm.tp, 1);
  const cell = (value, rowTotal, kind) => {
    const correct = kind === 'tn' || kind === 'tp';
    const alpha = 0.12 + 0.6 * (value / max);
    const names = { tn: 'True negative', fp: 'False positive', fn: 'False negative', tp: 'True positive' };
    return (
      <div className={`rounded-md p-2 flex flex-col items-center justify-center text-center min-h-[64px] ${kind === 'fn' ? 'ring-2 ring-warning/70' : ''}`}
        style={{ background: correct ? `rgba(98, 51, 186, ${alpha})` : `rgba(217, 70, 143, ${alpha * 0.8})` }}
        title={`${names[kind]}: ${int(value)}`}>
        <span className={`font-headline text-title-md tabular-nums ${alpha > 0.5 && correct ? 'text-white' : 'text-light-on-surface'}`}>{int(value)}</span>
        <span className={`font-mono text-[10px] leading-tight tabular-nums ${alpha > 0.5 && correct ? 'text-white/85' : 'text-light-on-surface-variant'}`}>
          {kind.toUpperCase()} · {rowTotal ? pct(value / rowTotal, 0) : '—'}
        </span>
      </div>
    );
  };
  return (
    <figure className="clay-subcard bg-light-surface-container-low rounded-lg p-3 flex flex-col gap-2 min-w-0">
      <figcaption className="flex items-center gap-2 min-w-0">
        <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: color }} />
        <span className="font-headline text-label-lg text-light-on-surface truncate" title={title}>{title}</span>
      </figcaption>
      {subtitle && <p className="font-mono text-mono-sm text-light-on-surface-variant -mt-1">{subtitle}</p>}
      <div className="grid grid-cols-[auto_1fr_1fr] gap-1.5 items-center" role="table" aria-label={`Confusion matrix ${title}`}>
        <span />
        <span className="font-body text-[11px] text-light-on-surface-variant text-center">Pred. no</span>
        <span className="font-body text-[11px] text-light-on-surface-variant text-center">Pred. anemia</span>
        <span className="font-body text-[11px] text-light-on-surface-variant pr-1">Actual no</span>
        {cell(cm.tn, neg, 'tn')}
        {cell(cm.fp, neg, 'fp')}
        <span className="font-body text-[11px] text-light-on-surface-variant pr-1">Actual anemia</span>
        {cell(cm.fn, pos, 'fn')}
        {cell(cm.tp, pos, 'tp')}
      </div>
    </figure>
  );
}
