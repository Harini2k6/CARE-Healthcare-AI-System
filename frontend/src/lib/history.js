/**
 * Browser-local prediction history (localStorage). Nothing is sent anywhere.
 *
 * Only summaries are stored: no patient names, ids or raw clinical inputs. A single prediction
 * stores the model, label, probability, threshold and how many inputs were imputed. A CSV run
 * stores row counts only.
 */
import { useSyncExternalStore } from 'react';

const KEY = 'care.history.v1';
const MAX_RECORDS = 500;
const listeners = new Set();

function read() {
  try {
    const parsed = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

let cache = read();

function write(records) {
  cache = records.slice(0, MAX_RECORDS);
  try {
    localStorage.setItem(KEY, JSON.stringify(cache));
  } catch {
    /* storage full or disabled: keep the in-memory copy for this session */
  }
  listeners.forEach((l) => l());
}

const newId = () => (crypto?.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

/** Store a summary of one /api/predict response. */
export function addPrediction(result) {
  write([{
    id: newId(),
    type: 'single',
    timestamp: result.prediction_timestamp ?? new Date().toISOString(),
    model_key: result.model_key,
    model: result.model,
    predicted_class: result.predicted_class,
    predicted_label: result.predicted_label,
    probability: result.anemia_probability,
    threshold: result.operating_threshold,
    imputed_count: result.imputed_inputs?.length ?? 0,
    // Optional fields of the short form that were left blank (null when not from the short form).
    blank_optional_count: result.form_blank_optional?.length ?? null,
    optional_total: result.form_optional_total ?? null,
    run_id: result.run_id ?? null,              // set when a training run's models were used
  }, ...cache]);
}

/** Store a summary of a CSV batch run (counts only). */
export function addBatch({ model_key, model, rows, succeeded, failed, predicted_anemia }) {
  write([{
    id: newId(),
    type: 'batch',
    timestamp: new Date().toISOString(),
    model_key,
    model,
    rows,
    succeeded,
    failed,
    predicted_anemia,
    predicted_label: `CSV batch: ${succeeded} of ${rows} rows predicted`,
  }, ...cache]);
}

export const removeRecord = (id) => write(cache.filter((r) => r.id !== id));
export const clearHistory = () => write([]);

function subscribe(listener) {
  listeners.add(listener);
  const onStorage = (e) => {
    if (e.key === KEY) {
      cache = read();
      listener();
    }
  };
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', onStorage);
  };
}

export function useHistory() {
  return useSyncExternalStore(subscribe, () => cache, () => cache);
}
