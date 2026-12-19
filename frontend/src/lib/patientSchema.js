/**
 * Builds the 73 prediction-form field definitions from the backend's OpenAPI schema
 * (components.schemas.PatientInput). Types, ranges, categories, nullability, descriptions and
 * examples all come from the API.
 *
 * The OpenAPI schema does not say which section a field belongs to, so SECTIONS is a static
 * layout map copied from the approved Phase 3 feature groups (backend/models/feature_schema.json).
 * It decides presentation only.
 */

import { getOpenApi } from '../api/careApi.js';

export const SECTIONS = [
  {
    id: 'hemoglobin',
    title: 'Hemoglobin',
    icon: 'bloodtype',
    blurb: 'Hemoglobin at the three antenatal checkpoints (g/dL). All three are required.',
    fields: ['hemoglobin_first_trimester', 'hemoglobin_second_trimester', 'hemoglobin_third_trimester'],
  },
  {
    id: 'pre_pregnancy',
    title: 'Pre-pregnancy history',
    icon: 'history_edu',
    blurb: 'History recorded at Consultation 1.',
    fields: ['preconception_consultation_recorded', 'previous_hepatitis_B_vaccination', 'previous_child_with_NTD',
      'family_history_of_NTD', 'pregestational_diabetes', 'epilepsy_on_anticonvulsants', 'folate_metabolism_disorder',
      'celiac_disease', 'inflammatory_bowel_disease', 'methotrexate_use', 'trimethoprim_use',
      'high_risk_folic_acid_indication'],
  },
  {
    id: 'first_trimester',
    title: 'First trimester',
    icon: 'counter_1',
    blurb: 'Consultation 1 and the first-trimester ultrasound (up to 13 weeks).',
    fields: ['maternal_age', 'bmi', 'blood_group', 'RhD', 'tobacco_use', 'alcohol_use',
      'other_psychoactive_substance_use', 'intimate_partner_violence', 'folic_acid_started', 'folic_acid_stopped',
      'potassium_iodide_started', 'fasting_glucose', 'HBsAg_first_trimester', 'HIV1_HIV2_antibodies_first_trimester',
      'rubella_first_trimester', 'toxoplasmosis_first_trimester', 'indirect_coombs_first_trimester',
      'cervical_cytology_status', 'blood_pressure_week6_systolic', 'blood_pressure_week6_diastolic', 'PAPP_A',
      'beta_hCG', 'nuchal_translucency_value', 'combined_screening_risk',
      'gestational_age_at_first_trimester_ultrasound_days'],
  },
  {
    id: 'second_trimester',
    title: 'Second trimester',
    icon: 'counter_2',
    blurb: 'Consultations 2–3 (16–22 weeks).',
    fields: ['blood_pressure_week16_systolic', 'blood_pressure_week16_diastolic',
      'potassium_iodide_supplementation_visit2', 'potassium_iodide_supplementation_visit3', 'AUDIT_result',
      'Goodwin_score_visit3', 'abdominal_circumference_second_trimester', 'biparietal_diameter_second_trimester',
      'femur_length_second_trimester', 'head_circumference_second_trimester', 'second_trimester_biometry',
      'second_trimester_anatomy_scan'],
  },
  {
    id: 'third_trimester',
    title: 'Third trimester',
    icon: 'counter_3',
    blurb: 'Consultations 4–6 (28–36 weeks), the last data available before prediction.',
    fields: ['blood_pressure_week29_systolic', 'blood_pressure_week29_diastolic',
      'repeated_third_trimester_blood_pressure_systolic', 'repeated_third_trimester_blood_pressure_diastolic',
      'third_trimester_24h_proteinuria_mg', 'referred_to_gestational_diabetes_clinic',
      'indirect_coombs_second_trimester', 'GBS_result', 'Goodwin_score_visit4', 'Goodwin_score_visit5',
      'Goodwin_score_visit6', 'potassium_iodide_supplementation_visit4', 'potassium_iodide_supplementation_visit5',
      'potassium_iodide_supplementation_visit6', 'estimated_fetal_weight_third_trimester',
      'estimated_fetal_weight_third_trimester_percentile', 'abdominal_circumference_third_trimester',
      'head_circumference_third_trimester', 'femur_length_third_trimester'],
  },
  {
    id: 'maternal_weight',
    title: 'Maternal weight',
    icon: 'monitor_weight',
    blurb: 'Used only to compute weight gain up to Consultation 6.',
    fields: ['visit1_weight_kg', 'visit6_weight_kg'],
  },
];

let schemaPromise = null;
/** Fetch /openapi.json once per page load and build the field definitions. */
export function loadPatientSchema() {
  if (!schemaPromise) {
    // No abort signal: the promise is shared, so one unmounting caller must not cancel it.
    schemaPromise = getOpenApi().then(buildPatientSchema);
    schemaPromise.catch(() => { schemaPromise = null; });   // allow a retry
  }
  return schemaPromise;
}

/** Split "Hemoglobin, 3rd trimester (g/dL). Allowed range 3-22 g/dL. null = ..." into parts. */
function parseDescription(description = '') {
  const parts = description.split(/\.\s+/);
  const label = parts[0].replace(/\.$/, '');
  const unitMatch = label.match(/\(([^)]*)\)\s*$/) || description.match(/Allowed range [\d.]+-[\d.]+ ([^.]+)\./);
  const unit = unitMatch ? unitMatch[1].split(/[;,]/)[0].trim() : '';
  return { label, unit };
}

/**
 * Returns { fields: {name: def}, order: [names], sections: [{...section, fields:[def]}] }.
 * def = { name, label, unit, kind: 'number'|'binary'|'category', required, nullable,
 *         min, max, options, example, description }
 */
export function buildPatientSchema(openapi) {
  const schema = openapi?.components?.schemas?.PatientInput;
  if (!schema?.properties) throw new Error('The backend OpenAPI schema has no PatientInput definition.');
  const required = new Set(schema.required ?? []);
  const fields = {};
  for (const [name, prop] of Object.entries(schema.properties)) {
    const variants = prop.anyOf ?? [prop];
    const nullable = variants.some((v) => v.type === 'null');
    const base = variants.find((v) => v.type !== 'null') ?? {};
    let kind = 'number';
    if (base.enum) kind = 'category';
    else if (base.type === 'integer') kind = 'binary';
    const { label, unit } = parseDescription(prop.description);
    fields[name] = {
      name,
      label: label || prop.title || name,
      unit: kind === 'number' ? unit : '',
      kind,
      required: required.has(name),
      nullable,
      min: base.minimum,
      max: base.maximum,
      options: base.enum ?? null,
      example: prop.examples?.[0],
      description: prop.description ?? '',
    };
  }
  const order = Object.keys(fields);
  const placed = new Set(SECTIONS.flatMap((s) => s.fields));
  const unplaced = order.filter((n) => !placed.has(n));
  const sections = SECTIONS.map((s) => ({ ...s, fields: s.fields.filter((n) => fields[n]).map((n) => fields[n]) }));
  if (unplaced.length) {
    // A field the static map does not know: still shown, never dropped.
    sections.push({ id: 'other', title: 'Other inputs', icon: 'more_horiz', blurb: '', fields: unplaced.map((n) => fields[n]) });
  }
  return { fields, order, sections };
}

/**
 * Convert one form or CSV value (string) to the typed API value.
 * Returns { value } or { error }. An empty string means "not recorded" (null) only where the
 * API allows null. Nothing is filled in or clipped.
 */
export function coerceValue(def, raw) {
  const text = raw === null || raw === undefined ? '' : String(raw).trim();
  if (text === '') {
    return def.nullable ? { value: null } : { error: 'is required (cannot be left empty)' };
  }
  if (def.kind === 'category') {
    return def.options.includes(text)
      ? { value: text }
      : { error: `must be one of: ${def.options.join(', ')} (got "${text}")` };
  }
  const num = Number(text);
  if (!Number.isFinite(num)) return { error: `must be a number (got "${text}")` };
  if (def.kind === 'binary') {
    return num === 0 || num === 1 ? { value: num } : { error: `must be 0 or 1 (got "${text}")` };
  }
  // Same limits the backend enforces (from the OpenAPI minimum/maximum). Reported, never clipped.
  if ((def.min !== undefined && num < def.min) || (def.max !== undefined && num > def.max)) {
    return { error: `must be between ${def.min} and ${def.max}${def.unit ? ` ${def.unit}` : ''} (got ${text})` };
  }
  return { value: num };
}
