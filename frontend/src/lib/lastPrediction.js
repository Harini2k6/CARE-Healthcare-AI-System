/*
 * The last manual prediction, shown on the Dashboard after Manual Entry returns there.
 * sessionStorage (this tab only). It holds the backend's prediction response, which contains
 * no clinical input values: only the result, the model, the threshold, warnings and the names
 * of imputed inputs.
 */
const MANUAL_KEY = 'care.manualPrediction.v1';

export function saveManualPrediction(result) {
  try { sessionStorage.setItem(MANUAL_KEY, JSON.stringify(result)); } catch { /* storage disabled */ }
}

export function loadManualPrediction() {
  try {
    const v = JSON.parse(sessionStorage.getItem(MANUAL_KEY) ?? 'null');
    return v && typeof v === 'object' && typeof v.predicted_class === 'number' ? v : null;
  } catch {
    return null;
  }
}

export function clearManualPrediction() {
  try { sessionStorage.removeItem(MANUAL_KEY); } catch { /* storage disabled */ }
}
