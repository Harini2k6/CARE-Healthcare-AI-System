import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { CareApiError, predict } from '../api/careApi.js';
import MascotSlot from '../components/mascot/MascotSlot.jsx';
import FieldInput from '../components/predict/FieldInput.jsx';
import ModelSelect, { useModelList } from '../components/predict/ModelSelect.jsx';
import { ErrorState, LoadingState } from '../components/ui/States.jsx';
import { addPrediction } from '../lib/history.js';
import { coerceValue, loadPatientSchema } from '../lib/patientSchema.js';
import { clearManualPrediction, saveManualPrediction } from '../lib/lastPrediction.js';
import { useApi } from '../lib/useApi.js';

/*
 * Manual prediction: a short form with 12 of the model's 73 inputs.
 *
 * The model's feature schema is unchanged. POST /api/predict still receives all 73 inputs: the
 * fields on this form carry the user's values, and every other input (and any optional field left
 * blank) is sent as null = "not recorded". The saved model pipeline imputes those values itself
 * (median for numbers, most frequent for yes/no, missing-category handling for categories); the
 * frontend never fills in a number.
 *
 * Minimum information: the three antenatal hemoglobin values. The backend requires them (they
 * cannot be null) and they carry most of the saved models' weight. Field types, ranges, units and
 * categories come from the backend's OpenAPI schema; only the labels and grouping are set here.
 */

// The short form. Chosen from the saved models: the hemoglobin values (and the features computed
// from them) carry most of their weight; the recommended Logistic Regression also uses the
// second-trimester anatomy scan. The weights feed the computed weight gain.
const FORM = [
  {
    id: 'hemoglobin', title: 'Hemoglobin', icon: 'bloodtype',
    blurb: 'Hemoglobin from the antenatal blood tests. All three are required.',
    fields: [
      ['hemoglobin_first_trimester', 'Hemoglobin, 1st trimester', 'Measured up to 13 weeks'],
      ['hemoglobin_second_trimester', 'Hemoglobin, 2nd trimester', 'Measured at 14–27 weeks'],
      ['hemoglobin_third_trimester', 'Hemoglobin, 3rd trimester', 'Measured from 28 weeks'],
    ],
  },
  {
    id: 'mother', title: 'About the mother', icon: 'person',
    blurb: 'Optional. Leave a field blank if it is not known.',
    fields: [
      ['maternal_age', 'Age', 'In years, at the first visit'],
      ['bmi', 'Body-mass index (BMI)', 'At the first visit'],
      ['visit1_weight_kg', 'Weight at the first visit', 'At booking (visit 1)'],
      ['visit6_weight_kg', 'Weight at visit 6 (34–36 weeks)', 'Latest antenatal weight'],
    ],
  },
  {
    id: 'checks', title: 'Pregnancy checks', icon: 'monitor_heart',
    blurb: 'Optional. Leave a field blank if it is not known.',
    fields: [
      ['second_trimester_anatomy_scan', 'Second-trimester anatomy scan', 'normal or abnormal'],
      ['fasting_glucose', 'Fasting blood glucose', 'Measured in the first trimester'],
      ['blood_pressure_week29_systolic', 'Blood pressure at week 29, systolic', 'The upper number'],
      ['blood_pressure_week29_diastolic', 'Blood pressure at week 29, diastolic', 'The lower number'],
    ],
  },
];
const FORM_FIELDS = FORM.flatMap((s) => s.fields.map(([name]) => name));

const MASCOT_CAPTION = {
  idle: 'Ready when you are',
  thinking: 'Reviewing your entries',
  concerned: 'Some fields need attention',
  processing: 'Running the prediction',
  error: 'The backend returned an error',
};

// The backend's key for the Dummy Classifier baseline (see backend/app/schemas.py ModelKey).
const BASELINE_MODEL_KEY = 'dummy';

const emptyValues = () => Object.fromEntries(FORM_FIELDS.map((n) => [n, '']));

export default function ManualEntryPage() {
  const schemaState = useApi(loadPatientSchema);
  const allModels = useModelList();
  // The Dummy Classifier is a chance-level baseline: it stays on the Models page for comparison
  // but is not offered for a patient prediction.
  const modelList = { ...allModels, models: allModels.models.filter((m) => m.model_key !== BASELINE_MODEL_KEY) };
  if (modelList.defaultKey === BASELINE_MODEL_KEY) modelList.defaultKey = modelList.models[0]?.model_key;
  const schema = schemaState.data;

  const [values, setValues] = useState(emptyValues);
  const [errors, setErrors] = useState({});
  const [banner, setBanner] = useState(null);
  const [model, setModel] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [mascotState, setMascotState] = useState('idle');
  const navigate = useNavigate();

  useEffect(() => { if (!model && modelList.defaultKey) setModel(modelList.defaultKey); }, [model, modelList.defaultKey]);

  if (schemaState.loading || (!schema && !schemaState.error)) {
    return <main className="flex-1 w-full max-w-[1000px] mx-auto px-3 sm:px-6 py-6"><LoadingState label="Loading the patient form…" /></main>;
  }
  if (schemaState.error) {
    return <main className="flex-1 w-full max-w-[1000px] mx-auto px-3 sm:px-6 py-6"><ErrorState title="Could not load the prediction form" error={schemaState.error} onRetry={schemaState.reload} /></main>;
  }

  const optional = FORM_FIELDS.filter((n) => schema.fields[n]?.nullable);
  const filledOptional = optional.filter((n) => values[n] !== '').length;

  const setField = (name, v) => {
    setValues((cur) => ({ ...cur, [name]: v ?? '' }));
    if (errors[name]) setErrors((cur) => { const next = { ...cur }; delete next[name]; return next; });
    if (mascotState === 'idle' || mascotState === 'concerned') setMascotState('thinking');
  };

  const loadExample = () => {
    // The synthetic example patient published in the backend's OpenAPI schema (form fields only).
    setValues(Object.fromEntries(FORM_FIELDS.map((n) => {
      const ex = schema.fields[n]?.example;
      return [n, ex === null || ex === undefined ? '' : String(ex)];
    })));
    setErrors({});
    setBanner(null);
    setMascotState('thinking');
  };

  const clearForm = () => {
    setValues(emptyValues());
    setErrors({});
    setBanner(null);
    setMascotState('idle');
  };

  const scrollToField = (name) => {
    const el = document.querySelector(`[data-field="${name}"]`);
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el?.querySelector('input,select,button')?.focus({ preventScroll: true });
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    const errs = {};
    // Every model input is sent; anything not on this form is null ("not recorded", imputed by the pipeline).
    const patient = Object.fromEntries(schema.order.map((n) => [n, null]));
    for (const name of FORM_FIELDS) {
      const def = schema.fields[name];
      if (!def) continue;
      const out = coerceValue(def, values[name]);
      if (!out.error) patient[name] = out.value;
      else if (def.nullable) errs[name] = `Value ${out.error}.`;
      // Required (hemoglobin) fields: an empty field and an out-of-range value get different messages.
      // The limits shown are the backend's own (OpenAPI minimum/maximum), checked by coerceValue.
      else if (String(values[name] ?? '').trim() === '') errs[name] = 'This field is required.';
      else errs[name] = `Enter a haemoglobin value within the permitted range (${def.min}–${def.max}${def.unit ? ` ${def.unit}` : ''}).`;
    }
    setErrors(errs);
    const bad = Object.keys(errs);
    if (bad.length) {
      const missingHb = bad.filter((n) => !schema.fields[n].nullable && values[n] === '').length;
      setBanner({
        title: missingHb ? 'The three hemoglobin values are needed for a prediction' : `${bad.length} field${bad.length > 1 ? 's need' : ' needs'} attention`,
        detail: missingHb
          ? 'CARE does not predict from an empty or nearly empty form: the hemoglobin measurements are the most important information the models use.'
          : 'Correct the highlighted values.',
        first: bad[0],
      });
      setMascotState('concerned');
      scrollToField(bad[0]);
      return;
    }
    setBanner(null);
    // A new patient: drop the previous result first, so a failed request never leaves an earlier
    // patient's result on the Dashboard.
    clearManualPrediction();
    setSubmitting(true);
    setMascotState('processing');
    try {
      const res = await predict(patient, model);
      // Which optional fields of this form were left blank (names only, no values).
      const result = { ...res, form_blank_optional: optional.filter((n) => values[n] === ''), form_optional_total: optional.length };
      addPrediction(result);
      saveManualPrediction(result);
      navigate('/', { state: { manualPrediction: true } });
    } catch (err) {
      setMascotState('error');
      if (err instanceof CareApiError && err.errors.length) {
        const serverErrs = {};
        err.errors.forEach((x) => { if (x.field && FORM_FIELDS.includes(x.field)) serverErrs[x.field] = x.message; });
        setErrors(serverErrs);
        const first = Object.keys(serverErrs)[0];
        setBanner({ title: 'The backend rejected the input', detail: `${err.message} ${err.errors.map((x) => `${x.field}: ${x.message}`).join('; ')}`, first });
        if (first) scrollToField(first);
      } else {
        setBanner({ title: 'Prediction failed', detail: err.message ?? String(err), backendDown: err?.status === 0 });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex-1 w-full max-w-[1000px] mx-auto px-3 sm:px-6 py-6 flex flex-col gap-6">
      <section className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex flex-col gap-2 min-w-0">
          <Link to="/" className="inline-flex items-center gap-1.5 text-light-primary font-headline text-label-lg hover:underline w-fit">
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">arrow_back</span>
            <span>Back to Dashboard</span>
          </Link>
          <h1 className="font-headline text-display-lg-mobile sm:text-display-lg text-light-on-background text-balance">Manual Patient Data Entry</h1>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose text-pretty">
            Enter what you know about the patient up to 34–36 weeks of pregnancy. Only the three hemoglobin values are required;
            leave anything else blank if it is not available.
          </p>
        </div>
        <MascotSlot slot="manual-entry-header" state={mascotState} title="CARE Assistant" subtitle={MASCOT_CAPTION[mascotState] ?? 'Ready when you are'} />
      </section>

      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
        {banner && (
          <div role="alert" className="clay-card bg-light-error-container text-light-on-error-container rounded-xl p-4 flex items-start gap-3">
            <span className="material-symbols-outlined text-[22px] shrink-0" aria-hidden="true">error</span>
            <div className="min-w-0 flex-1">
              <p className="font-headline text-label-lg">{banner.title}</p>
              <p className="font-body text-body-sm text-pretty break-words">{banner.detail}</p>
              {banner.backendDown && <p className="font-mono text-mono-sm break-all mt-1">cd C:\CARE\backend; python -m uvicorn app.main:app --port 8000</p>}
            </div>
          </div>
        )}

        {FORM.map((s) => (
          <section key={s.id} id={`section-${s.id}`} className="clay-card bg-light-surface rounded-xl p-4 sm:p-5 flex flex-col gap-4 scroll-mt-4">
            <header className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-md bg-light-secondary-container text-light-primary flex items-center justify-center shrink-0">
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">{s.icon}</span>
              </div>
              <div className="min-w-0">
                <h2 className="font-headline text-title-md text-light-on-surface">{s.title}</h2>
                <p className="font-body text-body-sm text-light-on-surface-variant text-pretty">{s.blurb}</p>
              </div>
            </header>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-5 gap-y-4">
              {s.fields.filter(([name]) => schema.fields[name]).map(([name, label, hint]) => (
                <FieldInput key={name} simple def={schema.fields[name]} label={label} hint={hint}
                  value={values[name]} error={errors[name]} onChange={(v) => setField(name, v)} />
              ))}
            </div>
          </section>
        ))}

        <section className="clay-card bg-light-surface rounded-xl p-4 sm:p-5 grid grid-cols-1 md:grid-cols-[1fr_auto] gap-4 items-end">
          <ModelSelect value={model} onChange={setModel} list={modelList} disabled={submitting} />
          <button type="button" onClick={loadExample} className="clay-btn-secondary bg-light-surface text-light-primary rounded-full px-4 py-3 font-headline text-label-lg inline-flex items-center justify-center gap-1.5">
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">science</span>Fill example patient
          </button>
          {modelList.error && <p className="font-body text-body-sm text-light-error">{modelList.error.message}</p>}
        </section>

        {filledOptional < optional.length && (
          <p id="missing-note" className="clay-subcard bg-warning-container text-on-warning-container rounded-xl px-4 py-3 font-body text-body-sm text-pretty flex items-start gap-2">
            <span className="material-symbols-outlined text-[18px] shrink-0" aria-hidden="true">info</span>
            {optional.length - filledOptional} of {optional.length} optional fields are blank. CARE can still predict: the model fills missing
            values from its training data, but the result may be less reliable.
          </p>
        )}

        <div className="clay-card bg-light-surface rounded-xl p-4 flex flex-wrap items-center justify-between gap-4 sticky bottom-3 z-10">
          <button type="button" onClick={clearForm} className="clay-btn-secondary bg-light-surface text-light-on-surface-variant rounded-full px-6 py-3 font-headline text-label-lg">Clear form</button>
          <button id="btn-submit-manual" type="submit" disabled={submitting || !model}
            className="clay-btn-primary text-light-on-primary rounded-full px-8 sm:px-10 py-3.5 inline-flex items-center justify-center gap-2.5 font-headline text-title-md disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary focus-visible:ring-offset-2">
            <span className={`material-symbols-outlined text-[22px]${submitting ? ' animate-spin' : ''}`} style={{ fontVariationSettings: "'FILL' 1" }} aria-hidden="true">{submitting ? 'sync' : 'play_arrow'}</span>
            <span>{submitting ? 'PREDICTING…' : 'PREDICT ANEMIA'}</span>
          </button>
        </div>
      </form>
    </main>
  );
}
