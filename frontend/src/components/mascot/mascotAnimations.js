/**
 * CARE mascot animation catalogue.
 *
 * Mirrors public/assets/mascot/animation_manifest.json, which was generated from the
 * GLB's animation samplers. CareMascot looks every clip up by name and warns in the console
 * if a name listed here is missing from the GLB.
 *
 * - All clips run at 30 fps and start at Blender frame 1.
 * - "once" clips end on the idle rest pose and hand back to `then`.
 * - processing and sleeping end on their own loop pose, so they get a longer cross-fade.
 */

export const MASCOT_GLB_URL = '/assets/mascot/CARE_Mascot_Test.glb';
export const MASCOT_PREVIEW_URL = '/assets/mascot/CARE_Mascot_Preview.png';
export const MASCOT_MANIFEST_URL = '/assets/mascot/animation_manifest.json';
export const MASCOT_FPS = 30;
export const DEFAULT_CLIP = 'idle';

/** clip name -> Blender frame range, loop behaviour and the clip that follows a one-shot. */
export const CLIPS = Object.freeze({
  idle:             { frames: [1, 151], loop: true,  then: null },
  wave:             { frames: [1, 97],  loop: false, then: 'idle' },
  thinking:         { frames: [1, 121], loop: true,  then: null },
  processing:       { frames: [1, 109], loop: true,  then: null },
  success:          { frames: [1, 76],  loop: false, then: 'idle' },
  concerned:        { frames: [1, 127], loop: true,  then: null },
  sleeping:         { frames: [1, 181], loop: true,  then: null },
  celebration:      { frames: [1, 106], loop: false, then: 'idle' },
  error:            { frames: [1, 91],  loop: false, then: 'idle' },
  no_anemia_result: { frames: [1, 121], loop: false, then: 'idle' },
  anemia_result:    { frames: [1, 136], loop: false, then: 'idle' },
});

export const CLIP_NAMES = Object.freeze(Object.keys(CLIPS));

/** Clips that do not end on the idle rest pose and need a softer blend. */
const OWN_LOOP_POSE = new Set(['processing', 'sleeping']);

/**
 * Application state -> clip. Pages describe *what is happening*. The mascot decides how to
 * show it. Every clip name also maps to itself.
 */
export const MASCOT_STATES = Object.freeze({
  ...Object.fromEntries(CLIP_NAMES.map((n) => [n, n])),
  greeting: 'wave',
  typing: 'thinking',
  reviewing: 'thinking',
  loading: 'processing',
  submitting: 'processing',
  warning: 'concerned',
  validation_error: 'concerned',
  empty: 'sleeping',
  inactive: 'sleeping',
});

export function clipForState(state) {
  return MASCOT_STATES[state] ?? DEFAULT_CLIP;
}

/** Choose the result clip from a /api/predict response (predicted_class 1 = anemia predicted). */
export function clipForPrediction(predictedClass) {
  return predictedClass === 1 ? 'anemia_result' : 'no_anemia_result';
}

export function clipDurationSeconds(name) {
  const [start, end] = CLIPS[name].frames;
  return (end - start) / MASCOT_FPS;
}

/** Cross-fade length in seconds when switching from one clip to another. */
export function crossfadeSeconds(from, to) {
  if (!from || from === to) return 0;
  return OWN_LOOP_POSE.has(from) || OWN_LOOP_POSE.has(to) ? 0.5 : 0.3;
}
