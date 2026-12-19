import { DISCLAIMER } from '../../lib/format.js';

/** Segmented toggle between the operating threshold and the default 0.50 threshold. */
export function ThresholdToggle({ value, onChange, className = '' }) {
  const options = [
    { id: 'operating', label: 'Operating threshold', short: 'Operating' },
    { id: 'default', label: 'Default 0.50', short: '0.50' },
  ];
  return (
    <div role="radiogroup" aria-label="Decision threshold" className={`clay-inset bg-light-surface-container-low rounded-full p-1 inline-flex gap-1 ${className}`}>
      {options.map((o) => {
        const active = value === o.id;
        return (
          <button key={o.id} type="button" role="radio" aria-checked={active} onClick={() => onChange(o.id)}
            className={`${active ? 'clay-btn-primary text-light-on-primary' : 'text-light-on-surface-variant hover:text-light-primary'} rounded-full px-3 sm:px-4 py-1.5 font-headline text-label-sm whitespace-nowrap transition-colors duration-state-change`}>
            <span className="hidden sm:inline">{o.label}</span><span className="sm:hidden">{o.short}</span>
          </button>
        );
      })}
    </div>
  );
}

/** The prominent synthetic-data warning required on every page. */
export function DisclaimerBanner({ className = '', compact = false }) {
  return (
    <div role="note" className={`bg-warning-container text-on-warning-container rounded-xl ${compact ? 'px-3 py-2' : 'px-4 py-3'} flex items-center gap-2.5 border border-warning/20 ${className}`}>
      <span className="material-symbols-outlined text-[20px] shrink-0" style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">warning</span>
      <p className="font-headline text-label-lg text-pretty">{DISCLAIMER}</p>
    </div>
  );
}

/** Small pill badge. */
export function Badge({ tone = 'primary', icon, children, className = '' }) {
  const tones = {
    primary: 'bg-light-primary text-light-on-primary',
    soft: 'bg-light-secondary-container text-light-on-secondary-container',
    success: 'bg-success-container text-on-success-container',
    warning: 'bg-warning-container text-on-warning-container',
    error: 'bg-light-error-container text-light-on-error-container',
    neutral: 'bg-light-surface-container text-light-on-surface-variant',
  };
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-body text-label-sm whitespace-nowrap ${tones[tone]} ${className}`}>
      {icon && <span className="material-symbols-outlined text-[14px]" aria-hidden="true">{icon}</span>}
      {children}
    </span>
  );
}

/** Stat tile in the Stitch "clay-subcard" style. */
export function StatTile({ label, value, hint, className = '' }) {
  return (
    <div className={`clay-subcard bg-light-surface-container-low rounded-md p-3 flex flex-col gap-0.5 min-w-0 ${className}`}>
      <span className="font-body text-label-sm text-light-on-surface-variant">{label}</span>
      <span className="font-headline text-headline-md text-light-on-surface tabular-nums">{value}</span>
      {hint && <span className="font-body text-body-sm text-light-on-surface-variant text-pretty">{hint}</span>}
    </div>
  );
}
