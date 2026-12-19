/** Display helpers. They only format backend values; they never compute metrics. */

export const DISCLAIMER = 'Trained on synthetic data – not for clinical use.';

export const METRICS = [
  { key: 'accuracy', label: 'Accuracy' },
  { key: 'precision', label: 'Precision' },
  { key: 'recall', label: 'Recall' },
  { key: 'f1', label: 'F1-score' },
  { key: 'f2', label: 'F2-score' },
  { key: 'roc_auc', label: 'ROC-AUC' },
];

/** One colour per model, from the Lavender Clay palette. The rule is drawn dashed in ink. */
export const MODEL_COLORS = {
  dummy: '#9A93A6',
  logistic_regression: '#6233BA',
  decision_tree: '#D9468F',
  random_forest: '#B45309',
  bagging: '#2E7D32',
  clinical_rule_hb_t3_lt_11: '#231942',
};

export const modelColor = (key) => MODEL_COLORS[key] ?? '#554B6E';

export function fmt(value, digits = 3) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return Number(value).toFixed(digits);
}

export function pct(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

export const int = (value) => (value === null || value === undefined ? '—' : Number(value).toLocaleString());

export function dateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

/** "estimated_fetal_weight" -> "Estimated fetal weight" */
export const humanize = (s) => (s ? s.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase()) : '');
