import {
  createAutomotiveStudio,
  zoomStudioCamera,
  resizeStudio,
  visibleModelBounds,
  createStudioFraming,
} from "./automotive-studio";
import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { buildBatteryModel } from "./battery-model";
import { batteryParts, type BatteryState } from "./battery-parts";

export function createBatteryRenderer(
  host: HTMLDivElement,
  initial: BatteryState,
  onSelect: (id: number) => void,
  onUnavailable: () => void,
) {
  const renderer = new T.WebGLRenderer({
    alpha: true,
    antialias: true,
    powerPreference: window.matchMedia("(pointer: coarse)").matches
      ? "low-power"
      : "high-performance",
  });
  host.append(renderer.domElement);
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(40, 1, 0.1, 60);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = false;
  controls.enableZoom = false;
  controls.enableDamping = false;
  controls.minPolarAngle = 0.25;
  controls.maxPolarAngle = Math.PI * 0.78;
  // One-finger vertical gestures remain available for page scrolling.
  controls.touches.ONE = T.TOUCH.ROTATE;
  renderer.domElement.style.touchAction = "pan-y";
  function resetView() {
    camera.position.set(9, 5.5, 8);
    controls.target.set(1, 1.8, 0);
    controls.update();
  }
  resetView();
  let studio: ReturnType<typeof createAutomotiveStudio>;
  try {
    studio = createAutomotiveStudio(renderer, scene);
  } catch (error) {
    controls.dispose();
    renderer.dispose();
    renderer.domElement.remove();
    throw error;
  }
  const model = buildBatteryModel();
  scene.add(model.group);
  const framing = createStudioFraming(host, camera, controls, model.group);
  const overlay = document.createElement("div");
  overlay.className =
    "suspension-annotations studio-annotations battery-annotations";
  const lines = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  overlay.append(lines);
  const labels = batteryParts.map((part) => {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    lines.append(line);
    const button = document.createElement("button");
    button.type = "button";
    button.title = part.name;
    button.setAttribute("aria-label", `${part.id} · ${part.name}`);
    button.innerText = String(part.id);
    button.onclick = () => onSelect(part.id);
    overlay.append(button);
    return { line, button, part };
  });
  host.append(overlay);
  const anchor = new T.Vector3(),
    bounds = new T.Box3();
  function annotate() {
    const width = host.clientWidth,
      height = host.clientHeight;
    labels.forEach(({ line, button, part }, i) => {
      const object = model.parts[i];
      bounds.setFromObject(object);
      bounds.getCenter(anchor);
      anchor.project(camera);
      const labelWidth = 32;
      button.textContent = String(part.id);
      button.style.width = `${labelWidth}px`;
      button.setAttribute("aria-pressed", String(state.selected === part.id));
      const left = i < 6,
        x = left ? 8 : width - labelWidth - 8,
        y = 48 + ((i % 6) * (height - 95)) / 6;
      button.style.left = `${x}px`;
      button.style.top = `${y}px`;
      button.dataset.selected = String(state.selected === part.id);
      line.setAttribute(
        "x1",
        String(left ? labelWidth + 8 : width - labelWidth - 8),
      );
      line.setAttribute("y1", String(y + 12));
      line.setAttribute("x2", String(((anchor.x + 1) * width) / 2));
      line.setAttribute("y2", String(((1 - anchor.y) * height) / 2));
      line.setAttribute("opacity", state.selected === part.id ? "1" : ".22");
    });
  }
  let state = { ...initial },
    paused = false,
    disposed = false,
    visible = true,
    time = 0,
    last = 0,
    frame = 0,
    autoStart = 0,
    autoPhase = 0;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let drawing = false;
  function render() {
    if (disposed || drawing) return;
    drawing = true;
    const effective = state.automatic
      ? (1 - Math.cos((time - autoStart) * 0.75 + autoPhase)) / 2
      : state.explosion;
    if (state.automatic) model.update(time, { ...state, explosion: 1 });
    else model.update(time, state);
    const fitted = framing.update(
      JSON.stringify([
        state.automatic ? 1 : state.explosion,
        "cutaway" in state ? state.cutaway : false,
      ]),
    );
    if (fitted) studio.fit(fitted);
    model.update(time, { ...state, explosion: effective });
    studio.render(
      camera,
      !paused &&
        !reduced.matches &&
        visible &&
        !document.hidden &&
        (state.automatic || state.explosion < 0.08),
    );
    annotate();
    drawing = false;
  }
  function tick(now: number) {
    if (disposed) return;
    frame = requestAnimationFrame(tick);
    if (last && now - last < 32) return;
    if (last) time += Math.min(now - last, 100) / 1000;
    last = now;
    render();
  }
  function sync() {
    cancelAnimationFrame(frame);
    last = 0;
    render();
    if (
      !disposed &&
      !paused &&
      !reduced.matches &&
      visible &&
      !document.hidden &&
      (state.automatic || state.explosion < 0.08)
    )
      frame = requestAnimationFrame(tick);
  }
  function resize() {
    const w = host.clientWidth || 700,
      h = host.clientHeight || 500;
    resizeStudio(renderer, w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    render();
  }
  const size = new ResizeObserver(resize);
  size.observe(host);
  const visibility = new IntersectionObserver((entries) => {
    visible = entries[0].isIntersecting;
    sync();
  });
  visibility.observe(host);
  controls.addEventListener("change", render);
  reduced.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  const ray = new T.Raycaster(),
    pointer = new T.Vector2();
  let downX = 0,
    downY = 0;
  function down(e: PointerEvent) {
    downX = e.clientX;
    downY = e.clientY;
  }
  function pick(e: PointerEvent) {
    if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6) return;
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set(
      ((e.clientX - rect.left) / rect.width) * 2 - 1,
      (-(e.clientY - rect.top) / rect.height) * 2 + 1,
    );
    ray.setFromCamera(pointer, camera);
    const hit = ray.intersectObject(model.group, true).find((intersection) => {
      let node: T.Object3D | null = intersection.object;
      while (node) {
        if (!node.visible || node.userData.ignorePick) return false;
        node = node.parent;
      }
      return true;
    });
    let object: T.Object3D | null = hit?.object ?? null;
    while (object) {
      if (object.userData.part) {
        onSelect(object.userData.part);
        break;
      }
      object = object.parent;
    }
  }
  function lost(e: Event) {
    e.preventDefault();
    dispose();
    onUnavailable();
  }
  renderer.domElement.addEventListener("pointerdown", down);
  renderer.domElement.addEventListener("pointerup", pick);
  renderer.domElement.addEventListener("webglcontextlost", lost);
  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(frame);
    size.disconnect();
    visibility.disconnect();
    controls.removeEventListener("change", render);
    controls.dispose();
    reduced.removeEventListener("change", sync);
    document.removeEventListener("visibilitychange", sync);
    renderer.domElement.removeEventListener("pointerdown", down);
    renderer.domElement.removeEventListener("pointerup", pick);
    renderer.domElement.removeEventListener("webglcontextlost", lost);
    model.dispose();
    studio.dispose();
    renderer.dispose();
    renderer.domElement.remove();
    overlay.remove();
  }
  try {
    resize();
    sync();
  } catch (error) {
    dispose();
    throw error;
  }
  return {
    zoomView(factor: number) {
      zoomStudioCamera(camera, controls.target, factor);
      render();
    },
    setState(value: BatteryState) {
      studio.invalidateShadows();
      if (value.automatic && !state.automatic) {
        autoStart = time;
        autoPhase = Math.acos(1 - 2 * T.MathUtils.clamp(state.explosion, 0, 1));
      }
      state = { ...value };
      sync();
    },
    setPaused(value: boolean) {
      paused = value;
      sync();
    },
    resetView() {
      framing.reset();
      studio.fit(visibleModelBounds(model.group));
      render();
    },
    dispose,
  };
}
export type BatteryRenderer = ReturnType<typeof createBatteryRenderer>;
