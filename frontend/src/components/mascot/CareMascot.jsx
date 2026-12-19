import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js';

import {
  CLIP_NAMES,
  DEFAULT_CLIP,
  MASCOT_GLB_URL,
  MASCOT_PREVIEW_URL,
  crossfadeSeconds,
} from './mascotAnimations.js';

/*
 * Loading strategy (BUG-08: the first Dashboard mount blocked the main thread for ~0.65 s).
 *
 * - This module (and three.js with it) is loaded lazily by MascotController, so the Dashboard renders
 *   first and shows the preview PNG while the mascot is prepared.
 * - The GLB (~10 MB) is downloaded and parsed once per page load (shared promise).
 * - The 3D "stage" (WebGL renderer, scene, lighting, skinned clone, animation mixer) is built once and
 *   reused: navigating between pages moves its canvas to the new slot instead of creating a new WebGL
 *   context and re-uploading textures and recompiling shaders every time.
 * - Building the stage is split into small steps with a yield to the browser between them: the
 *   environment map, each texture upload and the shader compilation (compileAsync) run as separate
 *   tasks, so no single task blocks input and rendering for long.
 * - If a second mascot is ever on screen at the same time, it gets its own stage, which is fully
 *   disposed when it unmounts. At most one long-lived WebGL context exists.
 */

// ---- GLB: download and parse once ---------------------------------------------------------
let gltfPromise = null;
function loadMascot(url) {
  if (!gltfPromise) {
    gltfPromise = new GLTFLoader().loadAsync(url).then((gltf) => {
      const found = new Set(gltf.animations.map((a) => a.name));
      const missing = CLIP_NAMES.filter((n) => !found.has(n));
      if (missing.length) console.warn('[CareMascot] clips missing from GLB:', missing);
      return gltf;
    });
    gltfPromise.catch(() => { gltfPromise = null; });   // allow a retry on the next mount
  }
  return gltfPromise;
}

// Let the browser render and handle input before the next step of the stage build.
const yieldToBrowser = () => new Promise((resolve) => {
  if (typeof window.requestIdleCallback === 'function') window.requestIdleCallback(() => resolve(), { timeout: 120 });
  else setTimeout(resolve, 16);
});

const pixelRatio = () => Math.min(window.devicePixelRatio || 1, 2);

// ---- the 3D stage --------------------------------------------------------------------------
async function buildStage(src) {
  // Start the download/parse at once (no main-thread cost); it runs while the stage is prepared.
  const gltfReady = loadMascot(src);
  gltfReady.catch(() => {});   // handled below; avoids an unhandled rejection if the build stops early
  await yieldToBrowser();   // let the page paint its first frame before any WebGL work
  // Throws if WebGL is unavailable; the caller shows the preview image instead.
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  const stage = { renderer, disposed: false };
  try {
    renderer.setPixelRatio(pixelRatio());
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
    renderer.domElement.setAttribute('aria-hidden', 'true');

    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xf4ecff, 0xfffdfb, 0.6));
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(2.5, 4, 3.5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0xfce7f3, 0.7);
    rim.position.set(-3, 2, -2.5);
    scene.add(rim);
    const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 100);
    Object.assign(stage, { scene, camera });

    await yieldToBrowser();
    if (stage.disposed) throw new Error('disposed');
    stage.pmrem = new THREE.PMREMGenerator(renderer);
    stage.envTexture = stage.pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = stage.envTexture;

    const gltf = await gltfReady;
    if (stage.disposed) throw new Error('disposed');
    await yieldToBrowser();
    const model = cloneSkinned(gltf.scene);
    scene.add(model);
    const mixer = new THREE.AnimationMixer(model);
    const actions = Object.fromEntries(gltf.animations.map((c) => [c.name, mixer.clipAction(c)]));
    mixer.addEventListener('finished', (e) => stage.onFinished?.(e.action.getClip().name));
    Object.assign(stage, { model, mixer, actions, current: null });

    // Upload the textures one per task (the 2048 px normal maps are the expensive ones).
    const textures = new Set();
    model.traverse((o) => {
      if (!o.isMesh) return;
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        for (const v of Object.values(m)) if (v && v.isTexture) textures.add(v);
      }
    });
    for (const t of textures) {
      await yieldToBrowser();
      if (stage.disposed) throw new Error('disposed');
      renderer.initTexture(t);
    }
    // Compile the shaders without blocking (uses KHR_parallel_shader_compile where available).
    await yieldToBrowser();
    if (stage.disposed) throw new Error('disposed');
    await renderer.compileAsync(scene, camera);
    return stage;
  } catch (err) {
    disposeStage(stage);
    throw err;
  }
}

function disposeStage(stage) {
  if (!stage || stage.renderer === null) return;
  stage.disposed = true;
  stage.mixer?.stopAllAction();
  stage.envTexture?.dispose();
  stage.pmrem?.dispose();
  stage.renderer.dispose();
  stage.renderer.forceContextLoss();
  stage.renderer.domElement.remove();
  stage.renderer = null;
}

// The long-lived stage, reused across navigations. `owner` is the mounted CareMascot using it.
const shared = { promise: null, owner: null };
function getSharedStage(src) {
  if (!shared.promise) {
    shared.promise = buildStage(src).then((stage) => {
      // If the GPU drops the context, build a fresh stage on the next mount.
      stage.renderer.domElement.addEventListener('webglcontextlost', () => {
        if (shared.promise && shared.stage === stage) { shared.promise = null; shared.stage = null; }
      });
      shared.stage = stage;
      return stage;
    });
    shared.promise.catch(() => { shared.promise = null; shared.stage = null; });   // retry on the next mount
  }
  return shared.promise;
}

/**
 * Renders the CARE 3D mascot and plays one named clip.
 *
 * Props:
 *  - clip: animation name from mascotAnimations.CLIPS (default "idle")
 *  - loop: repeat the clip (default true); one-shot clips hold their last frame
 *  - restartKey: change it to replay the current clip from the start
 *  - onClipFinished(name): called when a non-looping clip ends
 *  - label: accessible description
 *  - className: classes for the wrapper; give it a size, and the canvas fills it
 *
 * The preview PNG is shown while the model loads. It is also shown permanently if WebGL is
 * unavailable or the GLB fails to load. With prefers-reduced-motion the model is drawn
 * once, in its rest pose, and not animated.
 */
export default function CareMascot({
  clip = DEFAULT_CLIP,
  loop = true,
  restartKey = 0,
  onClipFinished,
  label = 'CARE mascot',
  className = '',
  src = MASCOT_GLB_URL,
  previewSrc = MASCOT_PREVIEW_URL,
}) {
  const hostRef = useRef(null);
  const stageRef = useRef(null);          // the attached stage: { mixer, actions, current, renderOnce, ... }
  const finishedRef = useRef(onClipFinished);
  const [status, setStatus] = useState('loading');   // loading | ready | fallback

  finishedRef.current = onClipFinished;

  // ---- attach a stage to this slot ------------------------------------------------------
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;

    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const token = {};
    const ownsShared = shared.owner === null && src === MASCOT_GLB_URL;
    if (ownsShared) shared.owner = token;
    const stagePromise = ownsShared ? getSharedStage(src) : buildStage(src);

    let stage = null;
    let detached = false;
    let frame = 0;
    let visible = true;
    let resizeObserver = null;
    let io = null;
    let dprQuery = null;
    const clock = new THREE.Clock();

    const renderOnce = () => stage?.renderer?.render(stage.scene, stage.camera);

    // Fit the whole character in view, with a small margin, whatever the slot's aspect ratio.
    const frameModel = () => {
      const { camera, model } = stage;
      const box = new THREE.Box3().setFromObject(model);
      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      const vFov = THREE.MathUtils.degToRad(camera.fov);
      const fitHeight = (size.y / 2) / Math.tan(vFov / 2);
      const fitWidth = (size.x / 2) / (Math.tan(vFov / 2) * camera.aspect);
      const distance = Math.max(fitHeight, fitWidth) * 1.18 + size.z / 2;
      camera.position.set(center.x, center.y + size.y * 0.04, center.z + distance);
      camera.lookAt(center);
      camera.near = distance / 100;
      camera.far = distance * 10;
      camera.updateProjectionMatrix();
    };

    const resize = () => {
      if (!stage?.renderer) return;
      const { width, height } = host.getBoundingClientRect();
      if (!width || !height) return;
      // Same canvas size in CSS pixels; only the drawing-buffer density follows the current DPR.
      if (stage.renderer.getPixelRatio() !== pixelRatio()) stage.renderer.setPixelRatio(pixelRatio());
      stage.renderer.setSize(width, height, false);
      stage.camera.aspect = width / height;
      stage.camera.updateProjectionMatrix();
      frameModel();
      renderOnce();
    };

    const tick = () => {
      frame = requestAnimationFrame(tick);
      const dt = Math.min(clock.getDelta(), 0.1);
      if (!visible || document.hidden) return;   // pause off-screen and in background tabs
      stage.mixer.update(dt);
      renderOnce();
    };

    // A DPR change (browser zoom, moving the window to another monitor) does not always resize the
    // host, so watch it directly. A resolution query matches one DPR only, so it is re-armed for the
    // new value on every change; exactly one listener is registered at a time.
    const onDprChange = () => { watchDpr(); resize(); };
    const watchDpr = () => {
      dprQuery?.removeEventListener?.('change', onDprChange);
      dprQuery = window.matchMedia?.(`(resolution: ${window.devicePixelRatio || 1}dppx)`) ?? null;
      dprQuery?.addEventListener?.('change', onDprChange);
    };

    stagePromise
      .then((s) => {
        if (detached) {
          if (!ownsShared) disposeStage(s);   // a private stage finished building after unmount
          return;
        }
        stage = s;
        // A reused stage may still hold the previous page's clip: start clean.
        stage.mixer.stopAllAction();
        stage.current = null;
        stage.restartKey = undefined;
        stage.reduceMotion = reduceMotion;
        stage.renderOnce = renderOnce;
        stage.onFinished = (name) => finishedRef.current?.(name);
        host.appendChild(stage.renderer.domElement);

        resizeObserver = new ResizeObserver(resize);
        resizeObserver.observe(host);
        io = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
        io.observe(host);
        watchDpr();

        stageRef.current = stage;
        resize();
        setStatus('ready');
        if (!reduceMotion) {
          clock.start();
          tick();
        }
      })
      .catch((err) => {
        if (detached) return;
        if (err?.message !== 'disposed') console.error('[CareMascot] could not load the mascot:', err);
        setStatus('fallback');
      });

    return () => {
      detached = true;
      cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      io?.disconnect();
      dprQuery?.removeEventListener?.('change', onDprChange);
      dprQuery = null;
      stageRef.current = null;
      if (stage) {
        stage.mixer.stopAllAction();
        stage.onFinished = null;
        stage.renderOnce = null;
        stage.renderer?.domElement.remove();
      }
      if (ownsShared) shared.owner = null;
      else if (stage) disposeStage(stage);
    };
  }, [src]);

  // ---- clip switching -------------------------------------------------------------------
  useEffect(() => {
    const stage = stageRef.current;
    if (status !== 'ready' || !stage) return;
    const next = stage.actions[clip] ?? stage.actions[DEFAULT_CLIP];
    if (!next) return;
    const prev = stage.current;
    if (prev === next && next.isRunning() && loop && restartKey === stage.restartKey) return;
    stage.restartKey = restartKey;

    next.reset();
    next.setLoop(loop ? THREE.LoopRepeat : THREE.LoopOnce, Infinity);
    next.clampWhenFinished = !loop;
    next.enabled = true;

    if (stage.reduceMotion) {
      // Draw a single still frame: the clip's first pose. No motion.
      stage.mixer.stopAllAction();
      next.play();
      stage.mixer.update(0);
      stage.renderOnce?.();
    } else if (prev && prev !== next) {
      next.play();
      prev.crossFadeTo(next, crossfadeSeconds(prev.getClip().name, next.getClip().name), false);
    } else {
      next.play();
    }
    stage.current = next;
  }, [clip, loop, restartKey, status]);

  return (
    <div ref={hostRef} className={`care-mascot ${className}`} role="img" aria-label={label}
         data-mascot-clip={clip} data-mascot-status={status}>
      <img
        src={previewSrc}
        alt=""
        aria-hidden="true"
        draggable="false"
        className="care-mascot__fallback"
        style={{ opacity: status === 'ready' ? 0 : 1, pointerEvents: 'none' }}
      />
    </div>
  );
}
