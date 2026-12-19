import { getModels } from '../../api/careApi.js';
import { useApi } from '../../lib/useApi.js';
import { fmt } from '../../lib/format.js';

/**
 * Model picker fed by GET /api/models (or a run's results). The backend's recommended model,
 * read from the API, is the default and is labelled "Recommended". The threshold shown is the
 * saved operating threshold the prediction endpoint will apply.
 */
export function useModelList() {
  const state = useApi(getModels);
  const models = state.data?.models ?? [];
  const defaultKey = state.data?.default_model ?? state.data?.recommended_model?.model_key ?? models[0]?.model_key;
  return { ...state, models, defaultKey };
}

export default function ModelSelect({ id = 'model-select', value, onChange, list, disabled, label = 'Prediction model' }) {
  const { models, loading, error } = list;
  return (
    <label htmlFor={id} className="flex flex-col gap-1.5 min-w-0">
      <span className="font-headline text-label-lg text-light-on-surface">{label}</span>
      <select id={id} value={value ?? ''} disabled={disabled || loading || !!error} onChange={(e) => onChange(e.target.value)}
        className="clay-input w-full rounded-md bg-light-surface-container-low border border-light-outline-variant px-4 py-3 font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-2 focus:ring-light-primary/20 focus:outline-none disabled:opacity-60">
        {loading && <option value="">Loading models…</option>}
        {error && <option value="">Models unavailable</option>}
        {models.map((m) => (
          <option key={m.model_key} value={m.model_key}>
            {m.model}{m.is_recommended ? ' — Recommended' : ''} (threshold {fmt(m.operating_threshold, 3)})
          </option>
        ))}
      </select>
    </label>
  );
}
