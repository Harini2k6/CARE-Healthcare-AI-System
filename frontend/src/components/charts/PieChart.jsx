import { fmt, int } from '../../lib/format.js';

const TAU = Math.PI * 2;

function arcPath(cx, cy, r, inner, start, end) {
  // A full circle cannot be drawn with one arc: split it in two.
  if (end - start >= TAU - 1e-9) {
    return `${arcPath(cx, cy, r, inner, start, start + Math.PI)} ${arcPath(cx, cy, r, inner, start + Math.PI, end)}`;
  }
  const p = (rad, a) => [cx + rad * Math.sin(a), cy - rad * Math.cos(a)];
  const large = end - start > Math.PI ? 1 : 0;
  const [x0, y0] = p(r, start);
  const [x1, y1] = p(r, end);
  const [x2, y2] = p(inner, end);
  const [x3, y3] = p(inner, start);
  return `M${x0},${y0} A${r},${r} 0 ${large} 1 ${x1},${y1} L${x2},${y2} A${inner},${inner} 0 ${large} 0 ${x3},${y3} Z`;
}

/**
 * Donut/pie chart. slices: [{ label, value, color }]. Percentages are computed from the given
 * counts for display only.
 */
export default function PieChart({ slices, centerLabel, centerValue, size = 220, donut = 0.58, title }) {
  const total = slices.reduce((s, d) => s + d.value, 0);
  const r = size / 2 - 4;
  const inner = r * donut;
  let angle = 0;
  const arcs = slices.map((s) => {
    const start = angle;
    angle += total ? (s.value / total) * TAU : 0;
    return { ...s, start, end: angle };
  });
  return (
    <figure className="flex flex-col sm:flex-row items-center gap-5 w-full">
      <svg viewBox={`0 0 ${size} ${size}`} className="w-44 h-44 sm:w-52 sm:h-52 shrink-0" role="img"
        aria-label={`${title ?? 'Pie chart'}: ${slices.map((s) => `${s.label} ${s.value}`).join(', ')}`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="#E7DCF7" />
        {arcs.map((a) => a.end > a.start && (
          <path key={a.label} d={arcPath(size / 2, size / 2, r, inner, a.start, a.end)} fill={a.color} stroke="#FFFDFB" strokeWidth="2">
            <title>{`${a.label}: ${int(a.value)} (${fmt((a.value / total) * 100, 1)}%)`}</title>
          </path>
        ))}
        {centerValue !== undefined && (
          <>
            <text x="50%" y="47%" textAnchor="middle" className="fill-[#231942]" style={{ font: '800 26px "Plus Jakarta Sans"' }}>{centerValue}</text>
            <text x="50%" y="59%" textAnchor="middle" className="fill-[#554B6E]" style={{ font: '500 12px "Instrument Sans"' }}>{centerLabel}</text>
          </>
        )}
      </svg>
      <figcaption className="flex flex-col gap-2.5 w-full min-w-0">
        {slices.map((s) => (
          <div key={s.label} className="flex items-start gap-2.5">
            <span className="w-3 h-3 rounded-full shrink-0 mt-1" style={{ background: s.color }} />
            <div className="min-w-0">
              <p className="font-body text-body-md text-light-on-surface text-pretty">{s.label}</p>
              <p className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                {int(s.value)} · {total ? fmt((s.value / total) * 100, 1) : '—'}%
              </p>
            </div>
          </div>
        ))}
      </figcaption>
    </figure>
  );
}
