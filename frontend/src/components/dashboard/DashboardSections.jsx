import { useState } from 'react';
import { Link } from 'react-router-dom';

import ConfusionMatrix from '../charts/ConfusionMatrix.jsx';
import GroupedBarChart from '../charts/GroupedBarChart.jsx';
import HBarChart from '../charts/HBarChart.jsx';
import MetricsTable from '../charts/MetricsTable.jsx';
import PieChart from '../charts/PieChart.jsx';
import RocChart from '../charts/RocChart.jsx';
import StackedBars from '../charts/StackedBars.jsx';
import Card from '../ui/Card.jsx';
import { Badge, StatTile, ThresholdToggle } from '../ui/Controls.jsx';
import { METRICS, fmt, humanize, int, modelColor, pct } from '../../lib/format.js';

/*
 * Dashboard analytics. Every number below is read from GET /api/dashboard. Nothing is
 * recomputed except display arithmetic (percent of a count, the rule's single ROC point
 * FPR = FP / (FP + TN) and TPR = TP / (TP + FN) from its own saved confusion matrix).
 */

const CLASS_COLORS = { 1: '#D9468F', 0: '#6233BA' };
const RULE_KEY = 'clinical_rule_hb_t3_lt_11';
const resultsKey = (t) => (t === 'operating' ? 'operating_threshold_results' : 'default_threshold_results');
const cmKey = (t) => (t === 'operating' ? 'operating_threshold' : 'default_threshold');

const slicesOf = (part) => [...part.slices]
  .sort((a, b) => b.class - a.class)
  .map((s) => ({ label: s.label, value: s.count, color: CLASS_COLORS[s.class] ?? '#9A93A6' }));

export function DatasetCards({ d }) {
  const all = d.class_distribution.all;
  const anemic = all.slices.find((s) => s.class === 1);
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <Card icon="pie_chart" title="Anemia vs no anemia" subtitle={`All ${int(all.total)} synthetic patients · label: ${d.class_distribution.label_rule}`}>
        <PieChart title="Class distribution" slices={slicesOf(all)} centerValue={pct(anemic?.fraction, 1)} centerLabel="anemic" />
      </Card>
      <Card icon="splitscreen" title="Train / test distribution" subtitle="Stratified split: class balance is preserved in both parts">
        <StackedBars title="Class balance in train and test splits" rows={[
          { label: `Training set (${pct(d.train_test_distribution.train.total / d.total_patients, 0)})`, total: d.train_test_distribution.train.total, segments: slicesOf(d.train_test_distribution.train) },
          { label: `Held-out test set (${pct(d.train_test_distribution.test.total / d.total_patients, 0)})`, total: d.train_test_distribution.test.total, segments: slicesOf(d.train_test_distribution.test) },
        ]} />
        <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">
          All metrics on this page are from the held-out test set: {int(d.test_set.n)} patients, {int(d.test_set.positives)} anemic. {d.evaluated_on}.
        </p>
      </Card>
    </div>
  );
}

export function RecommendedCard({ d }) {
  const rec = d.recommended_model;
  const m = d.model_comparison.models.find((x) => x.model_key === rec.model_key);
  const r = m?.operating_threshold_results;
  return (
    <Card icon="emoji_events" title="Recommended model" subtitle="Chosen on training cross-validation only — never on the test set"
      actions={<Badge tone="primary" icon="verified">Recommended</Badge>} className="h-full">
      <div className="flex flex-col gap-1">
        <p className="font-headline text-headline-lg text-light-primary">{rec.model}</p>
        <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">{rec.rule}.</p>
        {rec.equivalent_by_cv_roc_auc?.length > 1 && (
          <p className="font-body text-body-sm text-light-on-surface-variant">Within 1 SE ({fmt(rec.one_standard_error, 4)}): {rec.equivalent_by_cv_roc_auc.join(', ')}.</p>
        )}
      </div>
      {r && (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
          {METRICS.map((x) => <StatTile key={x.key} label={x.label} value={fmt(r[x.key], 3)} />)}
        </div>
      )}
      {m && (
        <p className="font-body text-body-sm text-light-on-surface-variant">
          Operating threshold {fmt(m.operating_threshold, 4)} · CV ROC-AUC {fmt(m.cv_roc_auc_mean, 3)} ± {fmt(m.cv_roc_auc_std, 3)} · test values shown.
        </p>
      )}
      <Link to="/models" className="font-headline text-label-lg text-light-primary hover:underline inline-flex items-center gap-1 mt-auto">
        Compare all five models<span className="material-symbols-outlined text-[18px]" aria-hidden="true">arrow_forward</span>
      </Link>
    </Card>
  );
}

export function ComparisonSection({ d }) {
  const [t, setT] = useState('operating');
  const rule = d.clinical_reference_rule;
  const series = [
    ...d.model_comparison.models.map((m) => ({
      key: m.model_key, label: m.model, color: modelColor(m.model_key),
      values: Object.fromEntries(METRICS.map((x) => [x.key, m[resultsKey(t)][x.key]])),
    })),
    { key: RULE_KEY, label: 'Clinical rule (reference)', color: modelColor(RULE_KEY), dashed: true,
      values: Object.fromEntries(METRICS.map((x) => [x.key, rule.results[x.key]])) },
  ];
  const rows = [
    ...d.model_comparison.models.map((m) => ({
      key: m.model_key, label: m.model, results: m[resultsKey(t)],
      badge: m.model_key === d.recommended_model.model_key ? <Badge tone="soft">Recommended</Badge> : null,
    })),
    { key: RULE_KEY, label: rule.name, results: rule.results, dashed: true, note: 'Fixed rule — same at both thresholds' },
  ];
  return (
    <Card icon="leaderboard" title="All five models — six test metrics"
      subtitle={t === 'operating' ? 'Each model at its saved operating threshold (chosen on training data for recall ≥ 0.90)' : 'All models at the default 0.50 threshold'}
      actions={<ThresholdToggle value={t} onChange={setT} />}>
      <GroupedBarChart title="Model comparison" groups={METRICS} series={series} />
      <MetricsTable rows={rows} caption="Model comparison table" />
    </Card>
  );
}

export function ConfusionSection({ d }) {
  const [t, setT] = useState('operating');
  const names = Object.fromEntries(d.model_comparison.models.map((m) => [m.model_key, m.model]));
  const models = d.model_comparison.models;
  const rule = d.confusion_matrices.models[RULE_KEY]?.operating_threshold;
  return (
    <Card icon="grid_view" title="Confusion matrices" subtitle={`Held-out test set (n = ${int(d.test_set.n)}). Rows = actual, columns = predicted. FN cells are outlined.`}
      actions={<ThresholdToggle value={t} onChange={setT} />}>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
        {models.map((m) => (
          <ConfusionMatrix key={m.model_key} title={names[m.model_key]} color={modelColor(m.model_key)}
            subtitle={`threshold ${fmt(m[resultsKey(t)].threshold, 3)}`}
            cm={d.confusion_matrices.models[m.model_key]?.[cmKey(t)]} />
        ))}
        {rule && <ConfusionMatrix title="Clinical rule (Hb T3 < 11)" color={modelColor(RULE_KEY)} subtitle="reference rule" cm={rule} />}
      </div>
    </Card>
  );
}

export function RocSection({ d }) {
  const names = Object.fromEntries(d.model_comparison.models.map((m) => [m.model_key, m.model]));
  const curves = Object.entries(d.roc_curves.models).map(([key, c]) => ({ key, label: names[key] ?? humanize(key), color: modelColor(key), fpr: c.fpr, tpr: c.tpr, auc: c.auc }));
  const cm = d.clinical_reference_rule.results.confusion_matrix;
  const points = cm ? [{ key: RULE_KEY, label: 'Clinical rule (Hb T3 < 11)', color: modelColor(RULE_KEY), fpr: cm.fp / (cm.fp + cm.tn), tpr: cm.tp / (cm.tp + cm.fn) }] : [];
  return (
    <Card icon="show_chart" title="ROC curves" subtitle="Test-set ROC curves of all five models; the clinical rule is a single point because it has no score">
      <RocChart curves={curves} points={points} />
    </Card>
  );
}

export function FalseNegativeSection({ d }) {
  const fa = d.false_negative_analysis;
  const models = d.model_comparison.models;
  const rule = d.clinical_reference_rule;
  const fnRows = [
    ...models.map((m) => ({
      key: m.model_key, label: m.model, color: modelColor(m.model_key),
      bars: [
        { key: 'operating', label: 'Operating threshold', value: fa.false_negatives_operating[m.model], display: `${int(fa.false_negatives_operating[m.model])} FN` },
        { key: 'default', label: '0.50 threshold', value: fa.false_negatives_default[m.model], display: `${int(fa.false_negatives_default[m.model])} FN` },
      ],
    })),
    { key: RULE_KEY, label: 'Clinical rule', color: modelColor(RULE_KEY), bars: [{ key: 'operating', label: 'Rule', value: rule.false_negative_analysis.fn, display: `${int(rule.false_negative_analysis.fn)} FN` }] },
  ];
  const deliveryTypes = [...new Set(Object.values(fa.models).flatMap((m) => Object.keys(m.miss_rate_by_delivery_type ?? {})))].sort();
  const allKeys = [...models.map((m) => m.model_key), RULE_KEY];
  const label = (k) => (k === RULE_KEY ? 'Clinical rule (reference)' : models.find((m) => m.model_key === k)?.model ?? k);
  const missSeries = allKeys.filter((k) => fa.models[k]).map((k) => ({
    key: k, label: label(k), color: modelColor(k), dashed: k === RULE_KEY,
    values: Object.fromEntries(deliveryTypes.map((dt) => [dt, fa.models[k].miss_rate_by_delivery_type?.[dt] ?? null])),
  }));
  const maxMiss = Math.max(0.1, ...missSeries.flatMap((s) => Object.values(s.values).filter((v) => v !== null)));
  const yMax = Math.ceil(maxMiss * 10) / 10;
  const ov = fa.overlap;
  const detailCols = [
    ['fn', 'FN', (v) => int(v)],
    ['miss_rate', 'Miss rate', (v) => pct(v, 1)],
    ['fn_near_threshold_9_5_to_9_9', 'FN with Hb 9.5–9.9', (v) => int(v)],
    ['fn_moderate_or_worse_lt_9_0', 'FN with Hb < 9.0', (v) => int(v)],
    ['fn_postpartum_hb_median', 'Median postpartum Hb', (v) => fmt(v, 1)],
    ['fn_hb_t3_median', 'Median Hb T3', (v) => fmt(v, 1)],
    ['fn_hb_t3_ge_11', 'FN with Hb T3 ≥ 11', (v) => int(v)],
    ['fn_probability_median', 'Median predicted prob.', (v) => fmt(v, 3)],
  ];
  return (
    <Card icon="person_search" iconTone="warning" title="False-negative analysis"
      subtitle={`Anemic patients the model missed, out of ${int(d.test_set.positives)} anemic patients in the test set (${fa.threshold} threshold unless stated)`}>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="flex flex-col gap-3 min-w-0">
          <h3 className="font-headline text-label-lg text-light-on-surface">False negatives per model</h3>
          <HBarChart title="False negatives by model" rows={fnRows} max={d.test_set.positives}
            barStyles={{ operating: { opacity: 1 }, default: { opacity: 0.4 } }}
            legend={[{ key: 'operating', label: 'Operating threshold' }, { key: 'default', label: 'Default 0.50' }]} />
          <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">
            Scale = all {int(d.test_set.positives)} anemic test patients.
            {models.filter((m) => m.operating_threshold_results.n_predicted_positive === m.operating_threshold_results.n).map((m) => (
              ` ${m.model} flags all ${int(m.operating_threshold_results.n)} test patients as anemic at its operating threshold, so it misses none.`
            ))}
          </p>
        </div>
        <div className="flex flex-col gap-3 min-w-0">
          <h3 className="font-headline text-label-lg text-light-on-surface">Miss rate by delivery type</h3>
          <GroupedBarChart title="Miss rate by delivery type" height={260} yMax={yMax}
            yTicks={[0, yMax / 4, yMax / 2, (3 * yMax) / 4, yMax]}
            format={(v, axis) => (axis ? `${Math.round(v * 100)}%` : pct(v, 1))}
            groups={deliveryTypes.map((dt) => ({ key: dt, label: humanize(dt) }))} series={missSeries} />
          <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">Delivery type is analysed after the fact only; it is never a model input.</p>
        </div>
      </div>

      {ov && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <StatTile label="Missed by all four ML models" value={int(ov.missed_by_all_four_ml_models)} hint={`Models: ${ov.models_compared.map(label).join(', ')}`} />
          <StatTile label="Missed by at least one" value={int(ov.missed_by_any_ml_model)} />
          <StatTile label="Shared misses: median postpartum Hb" value={`${fmt(ov.shared_fn_postpartum_hb_median, 1)} g/dL`} hint="Close to the 10.0 g/dL cut-off" />
          <StatTile label="Shared misses by delivery" value={Object.entries(ov.shared_fn_delivery_type ?? {}).map(([k, v]) => `${humanize(k)} ${v}`).join(' · ') || '—'} />
        </div>
      )}

      <div className="relative w-full overflow-x-auto clay-inset bg-light-surface-container-low rounded-xl">
        <table className="w-full min-w-[820px] text-left">
          <caption className="sr-only">False-negative details per model</caption>
          <thead>
            <tr className="border-b border-light-outline-variant">
              <th scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant">Model</th>
              {detailCols.map(([k, l]) => <th key={k} scope="col" className="px-3 py-2.5 font-headline text-label-sm text-light-on-surface-variant text-right">{l}</th>)}
            </tr>
          </thead>
          <tbody>
            {allKeys.filter((k) => fa.models[k]).map((k) => (
              <tr key={k} className="border-b border-light-outline-variant/50 last:border-0">
                <th scope="row" className="px-3 py-2 font-body text-body-md text-light-on-surface font-normal">
                  <span className="inline-flex items-center gap-2"><span className="w-2.5 h-2.5 rounded-full" style={{ background: modelColor(k) }} />{label(k)}</span>
                </th>
                {detailCols.map(([c, , f]) => <td key={c} className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums text-light-on-surface">{f(fa.models[k][c])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function ClinicalRuleSection({ d }) {
  const rule = d.clinical_reference_rule;
  const rec = d.model_comparison.models.find((m) => m.model_key === d.recommended_model.model_key);
  const recR = rec?.operating_threshold_results;
  const fnRec = d.false_negative_analysis.models[d.recommended_model.model_key];
  return (
    <Card icon="rule" title="Clinical reference rule" subtitle={rule.note} actions={<Badge tone="neutral" icon="info">Reference only</Badge>}>
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_1.4fr] gap-5 items-start">
        <div className="flex flex-col gap-3">
          <div className="clay-inset bg-light-surface-container-low rounded-xl p-4">
            <p className="font-body text-body-sm text-light-on-surface-variant">Rule</p>
            <p className="font-mono text-mono-sm text-light-on-surface break-words">{rule.rule} → predict anemia</p>
          </div>
          <ConfusionMatrix title={rule.name} color={modelColor(RULE_KEY)} cm={rule.results.confusion_matrix} />
          <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">{rule.roc_auc_note}.</p>
        </div>
        <div className="flex flex-col gap-3 min-w-0">
          <h3 className="font-headline text-label-lg text-light-on-surface">Rule vs {rec?.model} (operating threshold)</h3>
          <div className="relative w-full overflow-x-auto clay-inset bg-light-surface-container-low rounded-xl">
            <table className="w-full min-w-[420px] text-left">
              <thead>
                <tr className="border-b border-light-outline-variant">
                  <th scope="col" className="px-3 py-2 font-headline text-label-sm text-light-on-surface-variant">Metric</th>
                  <th scope="col" className="px-3 py-2 font-headline text-label-sm text-light-on-surface-variant text-right">Clinical rule</th>
                  <th scope="col" className="px-3 py-2 font-headline text-label-sm text-light-primary text-right">{rec?.model}</th>
                </tr>
              </thead>
              <tbody>
                {METRICS.map((m) => (
                  <tr key={m.key} className="border-b border-light-outline-variant/50">
                    <th scope="row" className="px-3 py-2 font-body text-body-md text-light-on-surface font-normal">{m.label}</th>
                    <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{fmt(rule.results[m.key], 3)}</td>
                    <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{fmt(recR?.[m.key], 3)}</td>
                  </tr>
                ))}
                <tr className="border-b border-light-outline-variant/50">
                  <th scope="row" className="px-3 py-2 font-body text-body-md text-light-on-surface font-normal">False negatives</th>
                  <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{int(rule.false_negative_analysis.fn)}</td>
                  <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{int(fnRec?.fn)}</td>
                </tr>
                <tr>
                  <th scope="row" className="px-3 py-2 font-body text-body-md text-light-on-surface font-normal">Predicted positive</th>
                  <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{int(rule.results.n_predicted_positive)}</td>
                  <td className="px-3 py-2 font-mono text-mono-sm text-right tabular-nums">{int(recR?.n_predicted_positive)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Card>
  );
}

export function BestOnTestCard({ d }) {
  const b = d.best_on_test;
  return (
    <Card icon="insights" iconTone="accent" title="Best on the test set" subtitle={b.note}>
      <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        {Object.entries(b.metrics).map(([k, v]) => (
          <li key={k} className="clay-subcard bg-light-surface-container-low rounded-md p-3 flex flex-col gap-0.5 min-w-0">
            <span className="font-body text-label-sm text-light-on-surface-variant">{humanize(k).replace('Roc auc', 'ROC-AUC').replace(/\bf(\d)/i, 'F$1')}</span>
            <span className="font-headline text-title-md text-light-on-surface tabular-nums">{Number.isInteger(v.value) ? int(v.value) : fmt(v.value, 3)}</span>
            <span className="font-body text-body-sm text-light-on-surface-variant text-pretty">{v.models.join(', ')}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
