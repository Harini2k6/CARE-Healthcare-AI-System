import { MASCOT_PREVIEW_URL } from './mascotAnimations.js';

/**
 * The small "3D Mascot Slot" card that Stitch reserved in the header of the Models, History
 * and Manual Entry pages. The layout and classes are Stitch's.
 *
 * A 48 px circle is too small for the animated model (the GLB validation report finds the
 * result clips hard to tell apart below about 150 px), so the slot shows the rendered
 * preview image instead.
 */
export default function MascotSlot({ slot, state = 'idle', title = '3D Mascot Slot', subtitle = 'GLB container reserved' }) {
  return (
    <aside aria-label="CARE mascot" data-mascot-slot={slot} data-mascot-state={state} className="clay-mascot-mini rounded-xl px-5 py-4 w-full md:w-64 shrink-0 flex items-center gap-3.5">
      <div className="w-12 h-12 rounded-full bg-light-surface-container-low border border-light-outline-variant/70 flex items-center justify-center shrink-0 overflow-hidden">
        <img src={MASCOT_PREVIEW_URL} alt="" aria-hidden="true" className="w-full h-full object-cover" draggable="false" />
      </div>
      <div className="flex flex-col">
        <span className="font-headline text-label-lg text-light-on-surface" data-design-text-token="label-lg">{title}</span>
        <span className="font-body text-body-sm text-light-on-surface-variant" data-design-text-token="body-sm">{subtitle}</span>
      </div>
    </aside>
  );
}
