import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

import { getMetrics, getModels } from '../api/careApi.js';
import { MetricDonutGrid } from '../components/charts/MetricDonut.jsx';
import MascotController from '../components/mascot/MascotController.jsx';
import { clipForPrediction } from '../components/mascot/mascotAnimations.js';
import { AsyncBoundary } from '../components/ui/States.jsx';
import { METRICS, fmt, int, pct } from '../lib/format.js';
import { clearManualPrediction, loadManualPrediction } from '../lib/lastPrediction.js';
import { useApi } from '../lib/useApi.js';

/*
 * Dashboard: Stitch "care_dashboard", ported to React, with the animated CARE mascot.
 *
 * CARE is a manual patient-entry system: one patient's antenatal data (Manual Entry) ->
 * POST /api/predict -> back here, where the Prediction Result card shows the backend's answer.
 *
 * The best-performing model and its six metrics come from the existing approved evaluation
 * (GET /api/models: the saved model index's recommended model and selection rule; GET /api/metrics:
 * the held-out test-set results at each model's operating threshold). They never come from a
 * single patient's prediction, and no model is hardcoded as best.
 */

const CARD = 'clay-card bg-light-surface rounded-xl p-5 flex flex-col gap-4 h-full';
const ICON_BOX = 'w-9 h-9 rounded-md bg-light-secondary-container text-light-primary flex items-center justify-center shrink-0';

const loadEvaluation = (opts) => Promise.all([getModels(opts), getMetrics(opts)]).then(([models, metrics]) => ({ models, metrics }));

function CardHeader({ icon, title, subtitle, actions }) {
  return (
    <header className="flex items-start justify-between gap-2">
      <div className="flex items-center gap-2.5 min-w-0">
        <div className={ICON_BOX}>
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{icon}</span>
        </div>
        <div className="min-w-0">
          <h2 className="font-headline text-title-md text-light-on-surface" data-design-text-token="title-md">{title}</h2>
          {subtitle && <p className="font-body text-body-sm text-light-on-surface-variant text-pretty" data-design-text-token="body-sm">{subtitle}</p>}
        </div>
      </div>
      {actions}
    </header>
  );
}

/* E. Prediction Result: the backend's answer for the patient just entered (rendered only after a prediction) */
function PredictionResultCard({ manual, onClear }) {
  const anemia = manual.predicted_class === 1;
  const blank = manual.form_blank_optional ?? [];
  // The backend's own warnings, except its count of imputed inputs: that count includes the inputs
  // the short form does not ask for, which is explained in plain words below instead.
  const warnings = (manual.warnings ?? []).filter((w) => !/input\(s\) were not recorded/.test(w));
  return (
    <article id="prediction-result-card" className={`${CARD} ring-2 ring-light-primary/40`}>
      <CardHeader icon="track_changes" title="Prediction Result"
        actions={<button type="button" onClick={onClear} className="font-headline text-label-sm text-light-primary hover:underline shrink-0">Clear</button>} />
      <div id="prediction-populated-state" data-predicted-class={manual.predicted_class}
        className={`rounded-xl p-5 flex items-start gap-4 ${anemia ? 'bg-warning-container text-on-warning-container' : 'bg-success-container text-on-success-container'}`}>
        <span className="material-symbols-outlined text-[40px] shrink-0" style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">{anemia ? 'warning' : 'check_circle'}</span>
        <div className="flex flex-col gap-1 min-w-0">
          <span id="prediction-verdict" className="font-headline text-headline-lg tracking-wide">{anemia ? 'ANEMIA DETECTED' : 'NO ANEMIA DETECTED'}</span>
          <span className="font-body text-body-md">{anemia ? 'Postpartum anemia (Hb < 10.0 g/dL) is predicted for this patient.' : 'Postpartum anemia (Hb < 10.0 g/dL) is not predicted for this patient.'}</span>
        </div>
      </div>
      <dl className="grid grid-cols-1 sm:grid-cols-3 md:grid-cols-1 lg:grid-cols-3 gap-2.5">
        <div className="clay-subcard bg-light-surface-container-low rounded-md px-3 py-2.5">
          <dt className="font-body text-label-sm text-light-on-surface-variant">Anemia probability</dt>
          <dd id="prediction-probability" className="font-headline text-headline-md text-light-on-surface tabular-nums">{pct(manual.anemia_probability, 1)}</dd>
        </div>
        <div className="clay-subcard bg-light-surface-container-low rounded-md px-3 py-2.5">
          <dt className="font-body text-label-sm text-light-on-surface-variant">Decision threshold</dt>
          <dd className="font-headline text-headline-md text-light-on-surface tabular-nums">{pct(manual.operating_threshold, 1)}</dd>
        </div>
        <div className="clay-subcard bg-light-surface-container-low rounded-md px-3 py-2.5">
          <dt className="font-body text-label-sm text-light-on-surface-variant">Model used for this prediction</dt>
          <dd id="prediction-model" className="font-headline text-title-md text-light-on-surface">{manual.model}</dd>
          <dd className="font-body text-body-sm text-light-on-surface-variant">{manual.is_recommended_model ? 'the best-performing model (see below)' : 'chosen on the Manual Entry page'}</dd>
        </div>
      </dl>
      {blank.length > 0 && (
        <p id="prediction-missing-warning" className="bg-warning-container text-on-warning-container rounded-lg px-4 py-2.5 font-body text-body-sm text-pretty flex items-start gap-2">
          <span className="material-symbols-outlined text-[18px] shrink-0" aria-hidden="true">info</span>
          Some optional inputs were missing and were imputed using the training data ({blank.length} of {manual.form_optional_total} optional fields left blank).
        </p>
      )}
      {warnings.map((w) => <p key={w} className="font-body text-body-sm text-on-warning-container">⚠ {w}</p>)}
      <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">
        Inputs not asked on the short form are filled in by the model pipeline from its training data. {manual.disclaimer}
      </p>
    </article>
  );
}

/* F. Best Model: the saved model index's recommendation (training cross-validation, never the test set) */
function BestModelCard({ models }) {
  const rec = models.recommended_model;
  const info = models.models.find((m) => m.model_key === rec.model_key);
  const equivalent = rec.equivalent_by_cv_roc_auc ?? [];
  const tie = equivalent.length > 1;
  return (
    <article id="best-model-summary" className={CARD}>
      <CardHeader icon="emoji_events" title="Best-Performing Model"
        subtitle="From the existing evaluation of all five algorithms, not from this patient's prediction" />
      <div className="flex flex-col items-center gap-2 my-auto text-center">
        <span data-testid="best-model-name" className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-full bg-light-primary text-light-on-primary font-headline text-title-md">
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">workspace_premium</span>{rec.model}
        </span>
        {info?.cross_validation && (
          <p className="font-body text-body-md text-light-on-surface tabular-nums">
            Cross-validation ROC-AUC {fmt(info.cross_validation.roc_auc_mean, 3)} ± {fmt(info.cross_validation.roc_auc_std, 3)}
          </p>
        )}
        <p id="best-model-tie" className="font-body text-body-sm text-light-on-surface-variant text-pretty">
          {tie
            ? `Tie: ${equivalent.join(', ')} are within one standard error (${fmt(rec.one_standard_error, 4)}) of each other; ${rec.model} was chosen by the tie-break.`
            : `No other model is within one standard error (${fmt(rec.one_standard_error, 4)}), so there is no tie.`}
        </p>
      </div>
      <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">Selection rule: {rec.rule}. The Dummy Classifier is a baseline and is never selected.</p>
      <Link to="/models" className="self-center font-headline text-label-lg text-light-primary hover:underline">Compare all five models</Link>
    </article>
  );
}

/* G + I. The best model's six test-set metrics, one ring each */
function PerformanceMetricsCard({ models, metrics }) {
  const key = models.recommended_model.model_key;
  const r = metrics.models.find((m) => m.model_key === key)?.operating_threshold_results;
  return (
    <article id="performance-metrics-card" className="clay-card bg-light-surface rounded-xl p-5 flex flex-col gap-4">
      <CardHeader icon="bar_chart" title="Performance Metrics"
        subtitle={`${models.recommended_model.model} on the held-out test set (${int(metrics.test_set.n)} patients, ${int(metrics.test_set.positives)} anemic) at its operating threshold ${fmt(r?.threshold, 3)}`} />
      <MetricDonutGrid metrics={METRICS} values={r} size={84} className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3" />
    </article>
  );
}

export default function DashboardPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const arrivedWithPrediction = Boolean(location.state?.manualPrediction);
  const [manual, setManual] = useState(loadManualPrediction);
  const [mascotState, setMascotState] = useState(() => (arrivedWithPrediction && manual ? clipForPrediction(manual.predicted_class) : 'greeting'));
  const [mascotClip, setMascotClip] = useState('wave');
  const evaluation = useApi(loadEvaluation);
  const pendingScroll = useRef(false);

  // Back from Manual Entry: show the result once, then drop the router flag so a refresh does not
  // replay the result animation.
  useEffect(() => {
    if (!arrivedWithPrediction) return undefined;
    navigate(location.pathname, { replace: true, state: null });
    pendingScroll.current = true;
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Scroll to the Prediction Result once the page has its final height (after the evaluation has
  // loaded), keeping the bottom of the Enter Data Manually card in view just above it.
  useEffect(() => {
    if (!pendingScroll.current || evaluation.loading || !manual) return undefined;
    pendingScroll.current = false;
    const t = setTimeout(() => {
      const el = document.getElementById('prediction-result-card');
      if (el) window.scrollTo({ top: Math.max(0, el.getBoundingClientRect().top + window.scrollY - 140), behavior: 'smooth' });
    }, 150);
    return () => clearTimeout(t);
  }, [evaluation.loading, manual]);

  const onClear = useCallback(() => { clearManualPrediction(); setManual(null); setMascotState('idle'); }, []);

  let mascotCaption = 'Enter a patient’s data to get a prediction.';
  if (manual) mascotCaption = manual.predicted_class === 1 ? 'Anemia predicted for this patient. Please review the result.' : 'No anemia predicted for this patient.';

  return (
    <main className="flex-1 w-full max-w-[1360px] mx-auto px-3 sm:px-6 py-6">
      {/* Two columns: the mascot and welcome on the LEFT; Enter Data Manually and, after a successful
          prediction, the Prediction Result directly beneath it on the RIGHT. On narrow screens the
          columns stack: mascot, welcome, Enter Data Manually, Prediction Result. */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-start">

        {/* LEFT COLUMN: the CARE mascot in a fixed-size stage, then the welcome message */}
        <aside className="md:col-span-5 lg:col-span-4 flex flex-col gap-5">
          <section id="mascot-stage-dashboard" aria-label="CARE Assistant" data-mascot-slot="dashboard-hero" data-mascot-state={mascotState} data-mascot-clip={mascotClip}
            className="clay-mascot-stage rounded-2xl p-5 flex flex-col items-center gap-3 relative overflow-hidden">
            <div className="w-full max-w-[340px] h-[240px] sm:h-[300px] lg:h-[330px] mx-auto">
              <MascotController state={mascotState} onClipChange={setMascotClip} className="w-full h-full" />
            </div>
            <div className="bg-light-surface/80 rounded-lg px-4 py-3 clay-subcard w-full text-center">
              <p className="font-headline text-title-md text-light-on-surface" data-design-text-token="title-md">CARE Assistant</p>
              <p id="mascot-caption" className="font-body text-body-sm text-light-on-surface-variant text-pretty" data-design-text-token="body-sm">{mascotCaption}</p>
            </div>
          </section>

          <section id="welcome" className="flex flex-col gap-1.5 px-1">
            <h1 className="font-headline text-display-lg-mobile text-light-on-background text-balance" data-design-text-token="display-lg">
              Welcome to CARE
            </h1>
            <p className="font-body text-body-md text-light-on-surface-variant text-pretty" data-design-text-token="body-md">
              Clinical Anemia Risk Evaluator: enter one patient’s antenatal data, available by 34–36 weeks of pregnancy, and CARE predicts
              whether she will develop postpartum anemia (postpartum hemoglobin below 10.0 g/dL).
            </p>
          </section>
        </aside>

        {/* RIGHT COLUMN: Enter Data Manually, then this patient's Prediction Result immediately underneath.
            Before any prediction the entry card is centred beside the mascot. */}
        <div id="dashboard-right-column" className={`md:col-span-7 lg:col-span-8 flex flex-col gap-5 ${manual ? '' : 'md:self-center'}`}>
          {/* C. Manual Data Entry Card (Stitch card-action) */}
          <article data-component-id="card-action" data-component-type="card" data-component-variant="action" className="clay-card bg-light-surface rounded-xl p-5 flex flex-col sm:flex-row sm:items-center md:flex-col md:items-stretch lg:flex-row lg:items-center gap-5">
            <div className="flex flex-col gap-3 flex-1 min-w-0">
              <header className="flex items-center gap-3">
                <div className="w-11 h-11 rounded-md bg-light-secondary-container text-light-primary flex items-center justify-center shrink-0">
                  <span className="material-symbols-outlined text-[22px]" aria-hidden="true">edit_note</span>
                </div>
                <div>
                  <h2 className="font-headline text-title-md text-light-on-surface" data-design-text-token="title-md">Enter Data Manually</h2>
                  <p className="font-body text-body-sm text-light-on-surface-variant" data-design-text-token="body-sm">One patient at a time</p>
                </div>
              </header>
              <p className="font-body text-body-md text-light-on-surface-variant text-pretty" data-design-text-token="body-md">
                A short form: the three hemoglobin values are required, everything else is optional and can be left blank.
              </p>
              <div className="flex flex-wrap gap-2">
                {['3 required values', '8 optional values', 'Blank fields allowed'].map((c) => (
                  <span key={c} className="px-2.5 py-1 rounded-full bg-light-surface-container-low font-body text-body-sm text-light-on-surface-variant" data-design-text-token="body-sm">{c}</span>
                ))}
              </div>
            </div>
            <Link id="btn-enter-patient" to="/manual-entry" className="clay-btn-primary shrink-0 text-light-on-primary rounded-full px-8 py-3.5 inline-flex items-center justify-center gap-2 font-headline text-title-md transition-transform duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary">
              <span>Enter Patient Data</span>
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">arrow_forward</span>
            </Link>
          </article>

          {/* E. Prediction Result: only after a successful prediction */}
          {manual && <PredictionResultCard manual={manual} onClear={onClear} />}
        </div>
      </div>

      {/* Below both columns, only after a successful prediction: the Best-Performing Model and its six
          metrics from the approved evaluation (never from this patient's prediction). */}
      {manual && (
        <section id="analysis-results" aria-label="Best-performing model" className="flex flex-col gap-5 mt-6">
          <AsyncBoundary state={evaluation} title="Could not load the model evaluation"
            loading={(
              <p id="evaluation-loading" role="status" className="flex items-center gap-2 font-body text-body-sm text-light-on-surface-variant px-1">
                <span className="material-symbols-outlined text-[18px] animate-spin" aria-hidden="true">progress_activity</span>
                Loading the best-performing model…
              </p>
            )}>
            {({ models, metrics }) => (
              <>
                <BestModelCard models={models} />
                <PerformanceMetricsCard models={models} metrics={metrics} />
              </>
            )}
          </AsyncBoundary>
        </section>
      )}
    </main>
  );
}
