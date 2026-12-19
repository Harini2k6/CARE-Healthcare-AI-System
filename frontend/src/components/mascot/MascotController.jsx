import { Suspense, lazy, useCallback, useEffect, useState } from 'react';

import { CLIPS, MASCOT_PREVIEW_URL, clipForState } from './mascotAnimations.js';

// three.js (~530 kB) and the 3D mascot are loaded on demand, after the page has rendered. Until
// then the slot shows the same preview image CareMascot uses while the model loads.
const CareMascot = lazy(() => import('./CareMascot.jsx'));

function MascotPlaceholder({ label, className, clip }) {
  return (
    <div className={`care-mascot ${className}`} role="img" aria-label={label}
         data-mascot-clip={clip} data-mascot-status="loading">
      <img src={MASCOT_PREVIEW_URL} alt="" aria-hidden="true" draggable="false"
           className="care-mascot__fallback" style={{ pointerEvents: 'none' }} />
    </div>
  );
}

/**
 * Connects application state to mascot animation.
 *
 * Pages pass a *state* such as "processing", "success", "anemia_result" or "empty" rather than
 * a clip name. The controller then:
 *  - maps the state to a clip (mascotAnimations.MASCOT_STATES);
 *  - loops looping clips;
 *  - plays one-shot clips once and then hands over to their follow-up clip (usually idle);
 *  - replays a one-shot when `playKey` changes (e.g. a second successful upload).
 *
 * onClipChange(clip) reports the clip actually playing, e.g. for the "state: idle" pill
 * on the dashboard stage.
 */
export default function MascotController({
  state = 'idle',
  playKey = 0,
  label,
  className = '',
  onClipChange,
}) {
  const target = clipForState(state);
  const [clip, setClip] = useState(target);

  useEffect(() => {
    setClip(target);
  }, [target, playKey]);

  useEffect(() => {
    onClipChange?.(clip);
  }, [clip, onClipChange]);

  const handleFinished = useCallback((finished) => {
    const next = CLIPS[finished]?.then;
    if (finished === clip && next) setClip(next);
  }, [clip]);

  const config = CLIPS[clip] ?? CLIPS.idle;
  const text = label ?? `CARE mascot – ${clip.replace(/_/g, ' ')}`;
  return (
    <Suspense fallback={<MascotPlaceholder label={text} className={className} clip={clip} />}>
      <CareMascot
        clip={clip}
        loop={config.loop}
        restartKey={playKey}
        onClipFinished={handleFinished}
        label={text}
        className={className}
      />
    </Suspense>
  );
}
