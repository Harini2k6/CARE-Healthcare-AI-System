import { useState } from 'react';

import { getDashboard, getMetrics, getModels } from '../api/careApi.js';
import {
  BestOnTestCard, ClinicalRuleSection, DatasetCards, FalseNegativeSection, RocSection,
} from '../components/dashboard/DashboardSections.jsx';
import ConfusionMatrix from '../components/charts/ConfusionMatrix.jsx';
import GroupedBarChart from '../components/charts/GroupedBarChart.jsx';
import MetricsTable from '../components/charts/MetricsTable.jsx';
import { MetricDonutGrid } from '../components/charts/MetricDonut.jsx';
import PieChart from '../components/charts/PieChart.jsx';
import MascotSlot from '../components/mascot/MascotSlot.jsx';
import Card from '../components/ui/Card.jsx';
import { Badge, ThresholdToggle } from '../components/ui/Controls.jsx';
import { AsyncBoundary, SkeletonBlock } from '../components/ui/States.jsx';
import { METRICS, dateTime, fmt, humanize, int, modelColor, pct } from '../lib/format.js';
import { useApi } from '../lib/useApi.js';

/*
 * Models: Stitch "care_models", ported to React. The five CARE models from the approved
 * evaluation: GET /api/models (model details, selection rule and recommended model) and
 * GET /api/metrics (held-out test-set results). No metric, ranking or recommendation is hardcoded.
 * The five model cards come first, in a fixed order; detailed analysis (the comparison chart and
 * the GET /api/dashboard panels) sits in collapsed sections below them.
 */

// Display order of the five model cards (a presentation order only; it says nothing about rank).
const MODEL_ORDER = ['dummy', 'logistic_regression', 'decision_tree', 'random_forest', 'bagging'];
const byOrder = (key) => (a, b) => {
  const ia = MODEL_ORDER.indexOf(key(a));
  const ib = MODEL_ORDER.indexOf(key(b));
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
};

function SourceHeading({ title, badge, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 px-1 mt-2">
      <div className="flex flex-col gap-1 min-w-0">
        <h2 className="font-headline text-headline-lg text-light-on-background text-balance">{title}</h2>
        {children && <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">{children}</p>}
      </div>
      {badge}
    </div>
  );
}

/** Detailed academic analysis below the model cards: collapsed until the reader opens it. */
function Collapsible({ id, icon, title, subtitle, children }) {
  return (
    <details id={id} data-collapsible className="clay-card bg-light-surface rounded-xl p-4 sm:p-5 group">
      <summary className="cursor-pointer flex items-center gap-3 list-none">
        <span className="material-symbols-outlined text-[22px] text-light-primary transition-transform group-open:rotate-90 shrink-0" aria-hidden="true">chevron_right</span>
        <span className="material-symbols-outlined text-[20px] text-light-on-surface-variant shrink-0" aria-hidden="true">{icon}</span>
        <span className="flex flex-col min-w-0">
          <span className="font-headline text-title-md text-light-on-surface">{title}</span>
          {subtitle && <span className="font-body text-body-sm text-light-on-surface-variant text-pretty">{subtitle}</span>}
        </span>
      </summary>
      <div className="mt-5 flex flex-col gap-5">{children}</div>
    </details>
  );
}

/** The baseline analysis panels (GET /api/dashboard). Baseline data only. */
function BaselineAnalysis() {
  const dash = useApi((opts) => getDashboard(opts), []);
  return (
    <section id="baseline-analysis" aria-label="Baseline analysis" className="flex flex-col gap-6">
      <AsyncBoundary state={dash} title="Could not load the baseline analysis" loading={<SkeletonBlock className="h-80" />}>
        {(d) => (
          <>
            <DatasetCards d={d} />
            <RocSection d={d} />
            <FalseNegativeSection d={d} />
            <ClinicalRuleSection d={d} />
            <BestOnTestCard d={d} />
            <p className="font-body text-body-sm text-light-on-surface-variant px-1">Baseline results created {dateTime(d.results_created_utc)} · backend note: {d.disclaimer}</p>
          </>
        )}
      </AsyncBoundary>
    </section>
  );
}

// Short descriptions of each algorithm (from the Stitch design), keyed by API model_key.
const ROLES = {
  dummy: 'Baseline: predicts from the class prior only',
  logistic_regression: 'Linear probabilistic classifier',
  decision_tree: 'Interpretable rule-based tree',
  random_forest: 'Ensemble of randomised decision trees',
  bagging: 'Bootstrap aggregating meta-estimator',
};
const RULE_KEY = 'clinical_rule_hb_t3_lt_11';
const resultsKey = (t) => (t === 'operating' ? 'operating_threshold_results' : 'default_threshold_results');

const loadModelsPage = (opts) => Promise.all([getModels(opts), getMetrics(opts)]).then(([models, metrics]) => ({ models, metrics }));

function ParamTable({ best, grid }) {
  const keys = [...new Set([...Object.keys(best ?? {}), ...Object.keys(grid ?? {})])];
  if (!keys.length) return <p className="font-body text-body-sm text-light-on-surface-variant">No tunable hyperparameters.</p>;
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-left min-w-[320px]">
        <thead>
          <tr className="border-b border-light-outline-variant">
            <th scope="col" className="py-1.5 pr-3 font-headline text-label-sm text-light-on-surface-variant">Parameter</th>
            <th scope="col" className="py-1.5 pr-3 font-headline text-label-sm text-light-on-surface-variant">Selected</th>
            <th scope="col" className="py-1.5 font-headline text-label-sm text-light-on-surface-variant">Searched</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k} className="border-b border-light-outline-variant/40 last:border-0 align-top">
              <th scope="row" className="py-1.5 pr-3 font-mono text-mono-sm text-light-on-surface font-normal">{k}</th>
              <td className="py-1.5 pr-3 font-mono text-mono-sm text-light-primary font-bold">{JSON.stringify(best?.[k] ?? null)}</td>
              <td className="py-1.5 font-mono text-[12px] text-light-on-surface-variant break-words">{grid?.[k] ? grid[k].map((v) => JSON.stringify(v)).join(', ') : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ModelCard({ info, metrics, threshold, rank }) {
  const r = metrics?.[resultsKey(threshold)];
  const key = info.model_key;
  const color = modelColor(key);
  const cv = info.cross_validation;
  return (
    <article data-model-id={key} data-component-id="card-elevated" className={`clay-card bg-light-surface rounded-xl p-4 sm:p-6 flex flex-col gap-5 min-w-0${info.is_recommended ? ' ring-2 ring-light-primary/50' : ''}`}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-11 h-11 rounded-md flex items-center justify-center shrink-0 text-white" style={{ background: color }}>
            <span className="material-symbols-outlined text-[22px]" aria-hidden="true">model_training</span>
          </div>
          <div className="min-w-0">
            <h2 className="font-headline text-headline-md text-light-on-surface">{info.model}</h2>
            <p className="font-body text-body-sm text-light-on-surface-variant">{ROLES[key] ?? info.algorithm}{info.algorithm && <> · <span className="font-mono">{info.algorithm}</span></>}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {info.is_recommended && <Badge tone="primary" icon="workspace_premium">Best-performing model</Badge>}
          {rank !== undefined && (rank ? <Badge tone="soft" icon="format_list_numbered">CV rank #{rank}</Badge> : <Badge tone="neutral">Not eligible</Badge>)}
          <Badge tone="soft" icon="tune">{threshold === 'operating' ? `Threshold ${fmt(r?.threshold, 3)}` : 'Threshold 0.50'}</Badge>
        </div>
      </header>

      {/* One small doughnut per metric: its value out of 1.0, with the label and number shown */}
      <MetricDonutGrid metrics={METRICS} values={r} size={72} className="grid grid-cols-3 sm:grid-cols-6 gap-2.5" />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        <ConfusionMatrix title="Test confusion matrix" color={color} subtitle={`n = ${int(r?.n)}`} cm={r?.confusion_matrix} />
        <div className="clay-subcard bg-light-surface-container-low rounded-lg p-3 flex flex-col gap-2 min-w-0">
          <p className="font-headline text-label-lg text-light-on-surface">Predicted classes (test)</p>
          {r && (
            <PieChart size={160} title={`${info.model} predicted class split`} slices={[
              { label: 'Predicted anemia', value: r.n_predicted_positive, color: '#D9468F' },
              { label: 'Predicted no anemia', value: r.n - r.n_predicted_positive, color: '#6233BA' },
            ]} centerValue={pct(r.n_predicted_positive / r.n, 0)} centerLabel="flagged" />
          )}
        </div>
        <dl className="clay-subcard bg-light-surface-container-low rounded-lg p-3 grid grid-cols-1 gap-2 min-w-0">
          <div>
            <dt className="font-body text-label-sm text-light-on-surface-variant">CV ROC-AUC (training)</dt>
            <dd className="font-headline text-title-md text-light-on-surface tabular-nums">{fmt(cv?.roc_auc_mean, 3)} <span className="font-mono text-mono-sm text-light-on-surface-variant">± {fmt(cv?.roc_auc_std, 3)}</span></dd>
            <dd className="font-mono text-[12px] text-light-on-surface-variant break-words">{cv?.scheme} · {cv?.n_folds} folds{info.n_candidates ? ` · ${info.n_candidates} candidates` : ''}</dd>
          </div>
          <div>
            <dt className="font-body text-label-sm text-light-on-surface-variant">Operating threshold</dt>
            <dd className="font-headline text-title-md text-light-on-surface tabular-nums">{fmt(info.operating_threshold, 4)}</dd>
            <dd className="font-body text-body-sm text-light-on-surface-variant text-pretty">
              {humanize(info.threshold_rule)} (target recall {fmt(info.threshold_target_recall, 2)}, {info.threshold_target_met ? 'met' : 'not met'}); {info.threshold_source}.
            </dd>
          </div>
          <div>
            <dt className="font-body text-label-sm text-light-on-surface-variant">Training data</dt>
            <dd className="font-body text-body-sm text-light-on-surface">{int(info.train_rows)} rows · {int(info.train_positives)} anemic{info.trained_utc ? ` · trained ${dateTime(info.trained_utc)}` : ''}{info.sklearn_version ? ` · scikit-learn ${info.sklearn_version}` : ''}</dd>
          </div>
        </dl>
      </div>

      <details className="clay-inset bg-light-surface-container-low rounded-xl p-4 group">
        <summary className="font-headline text-label-lg text-light-on-surface cursor-pointer flex items-center gap-2">
          <span className="material-symbols-outlined text-[18px] transition-transform group-open:rotate-90" aria-hidden="true">chevron_right</span>
          Hyperparameters and out-of-fold training metrics
        </summary>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 mt-3">
          <ParamTable best={info.best_hyperparameters} grid={info.hyperparameter_grid} />
          {info.out_of_fold_metrics_at_operating_threshold && (
            <div className="flex flex-col gap-1.5">
              <p className="font-body text-body-sm text-light-on-surface-variant">Out-of-fold (training) results at the operating threshold:</p>
              <div className="grid grid-cols-3 gap-2">
                {METRICS.map((m) => (
                  <div key={m.key} className="bg-light-surface rounded-md px-2 py-1.5">
                    <p className="font-body text-[11px] text-light-on-surface-variant">{m.label}</p>
                    <p className="font-mono text-mono-sm tabular-nums">{fmt(info.out_of_fold_metrics_at_operating_threshold[m.key], 3)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </details>
    </article>
  );
}

/** The primary content: the five model cards, stacked in the fixed order. */
function ModelStack({ cards, threshold, setThreshold, label }) {
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 px-1">
        <h2 className="font-headline text-headline-md text-light-on-background">The five models</h2>
        <ThresholdToggle value={threshold} onChange={setThreshold} />
      </div>
      <section id="models-stack" aria-label={label} className="flex flex-col gap-5">
        {cards.map((c) => <ModelCard key={c.info.model_key} info={c.info} metrics={c.metrics} threshold={threshold} rank={c.rank} />)}
      </section>
    </>
  );
}

export default function ModelsPage() {
  const state = useApi(loadModelsPage);
  const [threshold, setThreshold] = useState('operating');

  return (
    <main className="flex-1 w-full max-w-[1280px] mx-auto px-3 sm:px-6 py-6 flex flex-col gap-6">
      <section className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex flex-col gap-2 min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-headline text-display-lg-mobile sm:text-display-lg text-light-on-background text-balance">Model Performance</h1>
            {state.data && (
              <span id="models-best-badge" role="status" className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-light-secondary-container text-light-on-secondary-container">
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">emoji_events</span>
                <span className="font-body text-label-sm">Best-performing model: {state.data.models.recommended_model.model}</span>
              </span>
            )}
          </div>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
            The five CARE machine-learning algorithms, trained on the approved synthetic dataset and evaluated on its held-out test set
            {state.data ? ` (${int(state.data.metrics.test_set.n)} patients, ${int(state.data.metrics.test_set.positives)} anemic)` : ''}.
            {state.data ? ` Target: ${state.data.models.target_definition}.` : ''}
          </p>
        </div>
        <MascotSlot slot="models-header" title="CARE Assistant" subtitle="Comparing five models" />
      </section>

      <AsyncBoundary state={state} title="Could not load model results" loading={<SkeletonBlock className="h-96" />}>
        {({ models, metrics }) => {
          const byKey = Object.fromEntries(metrics.models.map((m) => [m.model_key, m]));
          const rule = metrics.clinical_reference_rule;
          const series = [
            ...models.models.map((m) => ({
              key: m.model_key, label: m.model, color: modelColor(m.model_key),
              values: Object.fromEntries(METRICS.map((x) => [x.key, byKey[m.model_key]?.[resultsKey(threshold)]?.[x.key] ?? null])),
            })),
            ...(rule ? [{ key: RULE_KEY, label: 'Clinical rule (reference)', color: modelColor(RULE_KEY), dashed: true,
              values: Object.fromEntries(METRICS.map((x) => [x.key, rule.results[x.key]])) }] : []),
          ];
          const rows = [
            ...models.models.map((m) => ({
              key: m.model_key, label: m.model, results: byKey[m.model_key]?.[resultsKey(threshold)],
              badge: m.is_recommended ? <Badge tone="soft">Recommended</Badge> : null,
            })),
            ...(rule ? [{ key: RULE_KEY, label: rule.name, results: rule.results, dashed: true, note: 'Fixed rule — same at both thresholds' }] : []),
          ];
          return (
            <>
              <SourceHeading title="Five machine-learning models" badge={<Badge tone="neutral" icon="inventory_2">Approved synthetic dataset</Badge>}>
                Each card shows one algorithm’s six test-set metrics. The best-performing model is chosen by the selection rule: {models.recommended_model.rule}.
              </SourceHeading>
              <ModelStack cards={[...models.models].sort(byOrder((m) => m.model_key)).map((info) => ({ info, metrics: byKey[info.model_key] }))}
                threshold={threshold} setThreshold={setThreshold} label="Implemented machine learning models" />
              <p className="font-body text-body-sm text-light-on-surface-variant px-1">Results created {dateTime(metrics.results_created_utc)} · {metrics.evaluated_on}.</p>
              <h2 className="font-headline text-headline-md text-light-on-background px-1 mt-2">Detailed analysis</h2>
              <Collapsible id="baseline-comparison" icon="leaderboard" title="Comparison chart and table" subtitle="All five models and the clinical reference rule on the six test metrics">
                <Card icon="leaderboard" title="Comparison of all six metrics"
                  subtitle={threshold === 'operating' ? 'Each model at its saved operating threshold (training out-of-fold recall ≥ 0.90)' : `All models at the default ${fmt(metrics.default_threshold, 2)} threshold`}>
                  <GroupedBarChart title="Six-metric model comparison" groups={METRICS} series={series} />
                  <MetricsTable rows={rows} caption="Six-metric model comparison" />
                  <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">
                    Selection rule: {models.recommended_model.rule}. Test results were not used to choose a model.
                  </p>
                </Card>
              </Collapsible>
              <Collapsible id="baseline-analysis-section" icon="analytics" title="Baseline analysis" subtitle="Class balance, ROC curves, false-negative analysis, clinical reference rule and best results on the test set">
                <BaselineAnalysis />
              </Collapsible>
            </>
          );
        }}
      </AsyncBoundary>
    </main>
  );
}
