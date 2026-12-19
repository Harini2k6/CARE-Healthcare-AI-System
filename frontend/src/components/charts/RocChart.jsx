import { useState } from 'react';

import { fmt } from '../../lib/format.js';

/**
 * ROC curves. curves: [{ key, label, color, fpr: [], tpr: [], auc }]
 * points: [{ key, label, color, fpr, tpr }] are single operating points (e.g. the clinical rule).
 */
export default function RocChart({ curves, points = [], title = 'ROC curves' }) {
  const [focus, setFocus] = useState(null);
  const S = 360;
  const pad = { l: 44, r: 12, t: 12, b: 42 };
  const plot = S - pad.l - pad.r;
  const px = (v) => pad.l + v * plot;
  const py = (v) => pad.t + (1 - v) * plot;
  const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1];

  return (
    <figure className="w-full flex flex-col lg:flex-row gap-4 items-center lg:items-start">
      <svg viewBox={`0 0 ${S} ${S + 0}`} className="w-full max-w-[440px] h-auto shrink-0" role="img"
        aria-label={`${title}: ${curves.map((c) => `${c.label} AUC ${fmt(c.auc)}`).join(', ')}`}>
        <rect x={pad.l} y={pad.t} width={plot} height={plot} fill="#F8F1FD" rx="6" />
        {ticks.map((t) => (
          <g key={t}>
            <line x1={px(t)} x2={px(t)} y1={pad.t} y2={pad.t + plot} stroke="#E7DCF7" />
            <line x1={pad.l} x2={pad.l + plot} y1={py(t)} y2={py(t)} stroke="#E7DCF7" />
            <text x={px(t)} y={pad.t + plot + 16} textAnchor="middle" fill="#554B6E" style={{ font: '500 10px "Source Code Pro"' }}>{t}</text>
            <text x={pad.l - 6} y={py(t) + 3} textAnchor="end" fill="#554B6E" style={{ font: '500 10px "Source Code Pro"' }}>{t}</text>
          </g>
        ))}
        <text x={pad.l + plot / 2} y={S - 6} textAnchor="middle" fill="#231942" style={{ font: '700 11px "Plus Jakarta Sans"' }}>False positive rate</text>
        <text transform={`translate(12 ${pad.t + plot / 2}) rotate(-90)`} textAnchor="middle" fill="#231942" style={{ font: '700 11px "Plus Jakarta Sans"' }}>True positive rate (recall)</text>
        <line x1={px(0)} y1={py(0)} x2={px(1)} y2={py(1)} stroke="#7B7485" strokeDasharray="4 4" strokeWidth="1" />
        {curves.map((c) => {
          const d = c.fpr.map((f, i) => `${i ? 'L' : 'M'}${px(f).toFixed(1)},${py(c.tpr[i]).toFixed(1)}`).join(' ');
          const dim = focus && focus !== c.key;
          return (
            <path key={c.key} d={d} fill="none" stroke={c.color} strokeWidth={focus === c.key ? 3.2 : 2}
              strokeOpacity={dim ? 0.18 : 1} strokeLinejoin="round">
              <title>{`${c.label}: AUC ${fmt(c.auc)}`}</title>
            </path>
          );
        })}
        {points.map((p) => (
          <g key={p.key} opacity={focus && focus !== p.key ? 0.25 : 1}>
            <rect x={px(p.fpr) - 6} y={py(p.tpr) - 6} width="12" height="12" transform={`rotate(45 ${px(p.fpr)} ${py(p.tpr)})`} fill="#FFFDFB" stroke={p.color} strokeWidth="2.5" />
            <title>{`${p.label}: FPR ${fmt(p.fpr)}, TPR ${fmt(p.tpr)}`}</title>
          </g>
        ))}
      </svg>
      <figcaption className="flex flex-col gap-1.5 w-full">
        {curves.map((c) => (
          <button key={c.key} type="button" onMouseEnter={() => setFocus(c.key)} onMouseLeave={() => setFocus(null)}
            onFocus={() => setFocus(c.key)} onBlur={() => setFocus(null)}
            className="flex items-center justify-between gap-3 rounded-md px-2.5 py-1.5 hover:bg-light-surface-container-low text-left">
            <span className="inline-flex items-center gap-2 font-body text-body-md text-light-on-surface">
              <span className="w-5 h-1 rounded-full" style={{ background: c.color }} />{c.label}
            </span>
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">AUC {fmt(c.auc)}</span>
          </button>
        ))}
        {points.map((p) => (
          <button key={p.key} type="button" onMouseEnter={() => setFocus(p.key)} onMouseLeave={() => setFocus(null)}
            onFocus={() => setFocus(p.key)} onBlur={() => setFocus(null)}
            className="flex items-center justify-between gap-3 rounded-md px-2.5 py-1.5 hover:bg-light-surface-container-low text-left">
            <span className="inline-flex items-center gap-2 font-body text-body-md text-light-on-surface">
              <span className="w-3 h-3 rotate-45 border-2 bg-light-surface" style={{ borderColor: p.color }} />{p.label}
            </span>
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">single point</span>
          </button>
        ))}
        <p className="font-body text-body-sm text-light-on-surface-variant px-2.5 pt-1">Dashed diagonal = chance (AUC 0.5). Hover a model to highlight its curve.</p>
      </figcaption>
    </figure>
  );
}
