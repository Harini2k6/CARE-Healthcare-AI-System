/**
 * One prediction input, rendered from its OpenAPI-derived definition.
 * value conventions: '' = not filled in yet, null = explicitly "Not recorded",
 * anything else = the typed text / option.
 */
const INPUT = 'clay-input w-full rounded-md bg-light-surface-container-low border px-3.5 py-2.5 font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant/60 focus:border-light-primary focus:ring-2 focus:ring-light-primary/20 focus:outline-none disabled:opacity-50';

function Segmented({ name, options, value, onChange, invalid }) {
  return (
    <div role="radiogroup" aria-label={name} aria-invalid={invalid || undefined}
      className={`clay-inset bg-light-surface-container-low rounded-full p-1 grid gap-1 ${options.length === 3 ? 'grid-cols-3' : 'grid-cols-2'} ${invalid ? 'ring-2 ring-light-error/60' : ''}`}>
      {options.map((o) => {
        const active = value === o.value;
        return (
          <button key={String(o.value)} type="button" role="radio" aria-checked={active} onClick={() => onChange(o.value)}
            className={`${active ? (o.value === null ? 'bg-light-surface-container-high text-light-on-surface shadow-sm' : 'clay-btn-primary text-light-on-primary') : 'text-light-on-surface-variant hover:text-light-primary'} rounded-full px-2 py-1.5 font-headline text-label-sm whitespace-nowrap transition-colors duration-state-change`}>
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/*
 * simple (the short Manual Entry form): a friendlier `label` and `hint` may be passed, an empty
 * optional field simply means "not recorded" (no separate button), and the API name is hidden.
 */
export default function FieldInput({ def, value, error, onChange, simple = false, label, hint }) {
  const id = `field-${def.name}`;
  const notRecorded = value === null;
  const invalid = Boolean(error);
  const border = invalid ? 'border-light-error' : 'border-light-outline-variant';
  const range = def.kind === 'number' && def.min !== undefined ? `${def.min}–${def.max}${def.unit ? ` ${def.unit}` : ''}` : null;

  let control;
  if (def.kind === 'binary') {
    const opts = [{ value: '1', label: 'Yes' }, { value: '0', label: 'No' }];
    if (def.nullable && !simple) opts.push({ value: null, label: 'Not recorded' });
    control = <Segmented name={def.label} options={opts} value={value === '' ? undefined : value} onChange={onChange} invalid={invalid} />;
  } else if (def.kind === 'category') {
    control = (
      <select id={id} name={def.name} aria-invalid={invalid || undefined} value={notRecorded ? '__null__' : value}
        onChange={(e) => onChange(e.target.value === '__null__' ? null : e.target.value)} className={`${INPUT} ${border}`}>
        <option value="">{simple ? 'Not known' : 'Select…'}</option>
        {def.options.map((o) => <option key={o} value={o}>{o.replace(/_/g, ' ')}</option>)}
        {def.nullable && !simple && <option value="__null__">Not recorded</option>}
      </select>
    );
  } else {
    control = (
      <div className="flex items-stretch gap-2">
        <div className="relative flex-1 min-w-0 flex items-center">
          <input id={id} name={def.name} type="number" inputMode="decimal" step="any" min={def.min} max={def.max}
            aria-invalid={invalid || undefined} disabled={notRecorded}
            placeholder={notRecorded ? 'Not recorded' : simple && def.nullable ? 'Leave blank if unknown' : def.example !== undefined && def.example !== null ? `e.g. ${def.example}` : ''}
            value={notRecorded ? '' : value} onChange={(e) => onChange(e.target.value)}
            className={`${INPUT} ${border} ${def.unit ? 'pr-16' : ''}`} />
          {def.unit && <span className="absolute right-3 font-mono text-mono-sm text-light-on-surface-variant pointer-events-none truncate max-w-[56px]">{def.unit}</span>}
        </div>
        {def.nullable && !simple && (
          <button type="button" aria-pressed={notRecorded} onClick={() => onChange(notRecorded ? '' : null)}
            title="Mark this measurement as not recorded"
            className={`shrink-0 rounded-md px-2.5 font-headline text-label-sm border transition-colors ${notRecorded ? 'bg-light-surface-container-high border-light-outline text-light-on-surface' : 'border-light-outline-variant text-light-on-surface-variant hover:text-light-primary'}`}>
            {notRecorded ? 'Not rec.' : 'N/R'}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1.5 min-w-0" data-field={def.name}>
      <label htmlFor={def.kind === 'binary' ? undefined : id} className="font-headline text-label-lg text-light-on-surface text-pretty leading-snug">
        {label ?? def.label}{!def.nullable && <span className="text-light-error"> *</span>}
        {simple && def.nullable && <span className="font-body text-body-sm text-light-on-surface-variant font-normal"> (optional)</span>}
      </label>
      {control}
      <div className="flex flex-wrap justify-between gap-x-2 min-h-[16px]">
        {invalid
          ? <span className="font-body text-body-sm text-light-error" role="alert">{error}</span>
          : <span className="font-body text-body-sm text-light-on-surface-variant">{hint ?? (range ? `Range ${range}` : notRecorded ? 'Will be imputed by the model pipeline' : '')}</span>}
        {!simple && <span className="font-mono text-[11px] text-light-on-surface-variant/70 truncate max-w-full">{def.name}</span>}
      </div>
    </div>
  );
}
