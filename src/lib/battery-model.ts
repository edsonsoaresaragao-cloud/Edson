import * as T from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import {
  automotiveMesh,
  applyAutomotiveFinish,
  precisionCylinder,
  precisionTorus,
} from "./automotive-finish";
import { batteryParts, type BatteryState } from "./battery-parts";
const safe = (n: number, min: number, max: number) =>
  Number.isFinite(n) ? T.MathUtils.clamp(n, min, max) : min;
export function buildBatteryModel() {
  const group = new T.Group();
  group.name = "lead-acid-battery";
  const parts = batteryParts.map((p) => {
    const g = new T.Group();
    g.name = `battery-part-${p.id}`;
    g.userData = { part: p.id, partName: p.name };
    group.add(g);
    return g;
  });
  const materials: T.MeshPhysicalMaterial[] = [];
  function mat(color: number, metalness = 0.02, roughness = 0.5) {
    const m = new T.MeshPhysicalMaterial({ color, metalness, roughness });
    materials.push(m);
    return m;
  }
  const plastic = mat(0x151b22, 0.03, 0.4),
    edge = mat(0x303942, 0.04, 0.4),
    lead = mat(0x9fa8ae, 0.8, 0.45),
    label = mat(0xd9e0e2, 0.04, 0.6),
    white = mat(0xe9e4d4, 0, 0.86),
    green = mat(0x22875a, 0.04, 0.25),
    red = mat(0xbc342d, 0.02, 0.45),
    brown = mat(0x694030, 0.03, 0.93),
    negative = mat(0x737b7c, 0.16, 0.88);
  for (const m of [brown, negative, white])
    m.userData.automotiveSurface = "porous-active-material";
  const pixels = new Uint8Array(128 * 128 * 4);
  let seed = 371;
  for (let i = 0; i < pixels.length; i += 4) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    const v = 140 + (seed >>> 26);
    pixels[i] = pixels[i + 1] = pixels[i + 2] = v;
    pixels[i + 3] = 255;
  }
  const grain = new T.DataTexture(pixels, 128, 128);
  grain.wrapS = grain.wrapT = T.RepeatWrapping;
  grain.repeat.set(5, 5);
  grain.magFilter = T.LinearFilter;
  grain.needsUpdate = true;
  for (const m of [brown, negative, white]) {
    m.bumpMap = grain;
    m.bumpScale = 0.009;
    m.roughnessMap = grain;
  }
  function mesh(
    id: number,
    geo: T.BufferGeometry,
    m: T.Material = plastic,
    parent: T.Object3D = parts[id - 1],
  ) {
    const o = automotiveMesh(geo, m);
    parent.add(o);
    return o;
  }
  function box(
    id: number,
    w: number,
    h: number,
    d: number,
    x: number,
    y: number,
    z: number,
    m = plastic,
    r = 0.035,
    parent: T.Object3D = parts[id - 1],
  ) {
    const o = mesh(
      id,
      new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 3, h / 3, d / 3)),
      m,
      parent,
    );
    o.position.set(x, y, z);
    return o;
  }
  function cylinder(
    id: number,
    top: number,
    bottom: number,
    h: number,
    x: number,
    y: number,
    z: number,
    m = lead,
  ) {
    const o = mesh(id, precisionCylinder(top, bottom, h, 32), m);
    o.position.set(x, y, z);
    return o;
  }
  const front: T.Object3D[] = [],
    cutSide: T.Object3D[] = [];
  // Molded polypropylene case: an actual cavity, six compartments, retaining feet and ribs.
  box(5, 4.8, 0.2, 2.65, 0, 0.1, 0, plastic, 0.09);
  box(5, 4.83, 0.16, 2.69, 0, 0.27, 0, edge, 0.045);
  box(5, 3.2, 2.35, 0.1, -0.8, 1.39, 1.285, plastic, 0.045);
  front.push(box(5, 1.6, 2.35, 0.1, 1.6, 1.39, 1.285, plastic, 0.045));
  box(5, 4.8, 2.35, 0.12, 0, 1.39, -1.285, plastic, 0.045);
  box(5, 0.12, 2.35, 2.6, -2.34, 1.39, 0, plastic, 0.045);
  cutSide.push(box(5, 0.12, 2.35, 2.6, 2.34, 1.39, 0, plastic, 0.045));
  for (let i = 1; i < 6; i++)
    box(5, 0.055, 2.2, 2.48, -2.3 + i * (4.6 / 6), 1.3, 0, edge, 0.015);
  for (let i = 0; i < 17; i++) {
    const x = -2.25 + i * 0.28;
    const rib = box(5, 0.055, 2.15, 0.045, x, 1.35, 1.35, edge, 0.014);
    if (x > 0.8) front.push(rib);
    box(5, 0.055, 2.15, 0.045, x, 1.35, -1.35, edge, 0.014);
  }
  for (const z of [-1.38, 1.38])
    box(5, 4.9, 0.12, 0.14, 0, 0.1, z, plastic, 0.035);
  box(5, 2.3, 0.96, 0.018, -0.7, 1.45, 1.39, label, 0.018);
  for (let i = 0; i < 8; i++)
    box(
      5,
      0.9 - i * 0.06,
      0.026,
      0.022,
      -0.98,
      1.71 - i * 0.07,
      1.405,
      edge,
      0.005,
    );
  const boltShape = new T.Shape();
  boltShape.moveTo(0.1, 0.25);
  boltShape.lineTo(-0.14, -0.02);
  boltShape.lineTo(0.015, -0.02);
  boltShape.lineTo(-0.1, -0.27);
  boltShape.lineTo(0.18, 0.08);
  boltShape.lineTo(0.03, 0.08);
  boltShape.closePath();
  const bolt = mesh(
    5,
    new T.ExtrudeGeometry(boltShape, { depth: 0.012, bevelEnabled: false }),
    mat(0xe5ac2d, 0.15, 0.5),
  );
  bolt.position.set(0.03, 1.47, 1.415);
  // Cover with a labyrinth ridge, recessed six-cap strip and safety vent inserts.
  box(4, 4.96, 0.2, 2.8, 0, 2.65, 0, plastic, 0.07);
  box(4, 4.65, 0.1, 2.5, 0, 2.8, 0, edge, 0.045);
  box(4, 4.35, 0.08, 0.68, 0, 2.87, -0.18, plastic, 0.03);
  for (const z of [-1.13, 1.13])
    box(4, 4.55, 0.025, 0.045, 0, 2.87, z, plastic, 0.01);
  for (const x of [-2.3, 2.3]) {
    const vent = cylinder(4, 0.1, 0.1, 0.13, x, 2.71, 0.15, edge);
    vent.rotation.z = Math.PI / 2;
    const insert = mesh(4, new T.CircleGeometry(0.067, 24), white);
    insert.rotation.y = x > 0 ? Math.PI / 2 : -Math.PI / 2;
    insert.position.set(x + (x > 0 ? 0.075 : -0.075), 2.71, 0.15);
  }
  const centers = Array.from({ length: 6 }, (_, i) => -1.91 + i * 0.765);
  centers.forEach((x) => {
    cylinder(1, 0.19, 0.2, 0.09, x, 2.96, -0.18, edge);
    cylinder(1, 0.15, 0.17, 0.075, x, 3.025, -0.18, plastic);
    box(1, 0.18, 0.015, 0.027, x, 3.068, -0.18, lead, 0.005);
  });
  // Single-cell hydrometer (optional in real batteries).
  cylinder(2, 0.135, 0.11, 0.08, -1.16, 2.92, 0.64, plastic);
  cylinder(2, 0.09, 0.09, 0.014, -1.16, 2.967, 0.64, green);
  cylinder(2, 0.043, 0.043, 0.017, -1.16, 2.978, 0.64, white);
  const optical = cylinder(2, 0.065, 0.04, 0.45, -1.16, 2.55, 0.64, green);
  optical.name = "hydrometer-optical-stem";
  for (const sign of [-1, 1]) {
    const x = sign * 1.85,
      postZ = sign * 0.69;
    cylinder(3, 0.22, 0.25, 0.08, x, 2.86, postZ, sign > 0 ? red : edge);
    cylinder(
      3,
      sign > 0 ? 0.145 : 0.13,
      sign > 0 ? 0.19 : 0.17,
      0.37,
      x,
      3.06,
      postZ,
      lead,
    );
    const ring = mesh(3, precisionTorus(0.207, 0.016, 8, 24), lead);
    ring.rotation.x = Math.PI / 2;
    ring.position.set(x, 2.9, postZ);
    box(3, 0.16, 0.018, 0.035, x, 3.255, postZ, plastic, 0.004);
    if (sign > 0) box(3, 0.035, 0.018, 0.16, x, 3.257, postZ, plastic, 0.004);
  }
  // Plate grid with real diamond-shaped apertures (not a flat painted rectangle).
  function gridGeometry() {
    const w = 1.95,
      h = 1.92,
      s = new T.Shape();
    s.moveTo(-w / 2, -h / 2);
    s.lineTo(w / 2, -h / 2);
    s.lineTo(w / 2, h / 2);
    s.lineTo(0.68, h / 2);
    s.lineTo(0.68, h / 2 + 0.18);
    s.lineTo(0.39, h / 2 + 0.18);
    s.lineTo(0.39, h / 2);
    s.lineTo(-w / 2, h / 2);
    s.closePath();
    for (let row = 0; row < 32; row++)
      for (let col = 0; col < 20; col++) {
        const x = -0.87 + col * 0.092 + (row % 2 ? 0.046 : 0),
          y = -0.855 + row * 0.055;
        if (x > 0.89) continue;
        const p = new T.Path();
        p.moveTo(x, y + 0.021);
        p.lineTo(x + 0.034, y);
        p.lineTo(x, y - 0.021);
        p.lineTo(x - 0.034, y);
        p.closePath();
        s.holes.push(p);
      }
    const g = new T.ExtrudeGeometry(s, {
      depth: 0.025,
      bevelEnabled: true,
      bevelSegments: 1,
      steps: 1,
      bevelSize: 0.004,
      bevelThickness: 0.003,
    });
    g.translate(0, 0, -0.0125);
    g.rotateY(Math.PI / 2);
    return g;
  }
  const gridGeo = gridGeometry();
  function plate(
    id: number,
    x: number,
    m: T.MeshPhysicalMaterial,
    parent: T.Object3D = parts[id - 1],
    detailed = false,
  ) {
    if (detailed) {
      const frame = mesh(id, gridGeo, lead, parent);
      frame.position.set(x, 1.35, 0);
      if (m === brown) frame.scale.z = -1;
    }
    let face: T.Mesh;
    if (detailed) {
      const w = 1.83,
        h = 1.78,
        shape = new T.Shape();
      shape.moveTo(-w / 2, -h / 2);
      shape.lineTo(w / 2, -h / 2);
      shape.lineTo(w / 2, h / 2 - 0.3);
      shape.lineTo(w / 2 - 0.3, h / 2);
      shape.lineTo(-w / 2, h / 2);
      shape.closePath();
      const geo = new T.ExtrudeGeometry(shape, {
        depth: 0.04,
        bevelEnabled: true,
        bevelSegments: 2,
        bevelSize: 0.006,
        bevelThickness: 0.005,
      });
      geo.translate(0, 0, -0.02);
      geo.rotateY(Math.PI / 2);
      face = mesh(id, geo, m, parent);
      face.position.set(x + 0.022, 1.35, 0);
      if (m === brown) face.scale.z = -1;
      face.name = id === 12 ? "positive-active-mass" : "negative-active-mass";
    } else
      face = box(id, 0.043, 1.78, 1.81, x + 0.025, 1.39, 0, m, 0.009, parent);
    box(
      id,
      0.04,
      0.21,
      0.27,
      x,
      2.39,
      m === brown ? 0.535 : -0.535,
      lead,
      0.012,
      parent,
    );
    return face;
  }
  // Five complete cells plus the remaining plates of the cut-away example cell.
  centers.forEach((cx, cell) => {
    const bank = new T.Group();
    bank.name = `cell-stack-${cell + 1}`;
    parts[5].add(bank);
    for (let j = 0; j < 7; j++) {
      if (cell === 5 && j > 3) continue;
      const x = cx - 0.21 + j * 0.07;
      plate(6, x, j % 2 ? brown : negative, bank);
      if (j < 6)
        box(6, 0.009, 1.84, 1.87, x + 0.035, 1.39, 0, white, 0.003, bank);
    }
  });
  // Like-polarity rows are separated. Each intercell bridge joins positive to the next negative row.
  centers.forEach((cx) => {
    for (const z of [-0.535, 0.535])
      box(7, 0.55, 0.1, 0.18, cx, 2.43, z, lead, 0.028);
  });
  for (let i = 0; i < 5; i++) {
    const mid = (centers[i] + centers[i + 1]) / 2;
    const bridge = new T.CatmullRomCurve3([
      new T.Vector3(centers[i] + 0.25, 2.43, 0.535),
      new T.Vector3(mid, 2.49, 0.535),
      new T.Vector3(mid, 2.49, -0.535),
      new T.Vector3(centers[i + 1] - 0.25, 2.43, -0.535),
    ]);
    const wire = mesh(7, new T.TubeGeometry(bridge, 24, 0.035, 8, false), lead);
    wire.name = "intercell-series-bridge-" + (i + 1);
  }
  for (const sign of [-1, 1])
    box(7, 0.18, 0.35, 0.18, sign * 1.85, 2.59, sign * 0.69, lead, 0.02);
  const last = centers[5];
  // Separate study layer: polyethylene ribs, exposed expanded grid, lug and active plates.
  box(8, 0.024, 1.97, 1.98, last + 0.07, 1.44, 0, white, 0.008);
  const ribs = new T.InstancedMesh(
    new RoundedBoxGeometry(0.018, 1.87, 0.022, 1, 0.004),
    white,
    18,
  );
  const transform = new T.Matrix4();
  for (let i = 0; i < 18; i++) {
    transform.makeTranslation(last + 0.092, 1.44, -0.89 + i * 0.104);
    ribs.setMatrixAt(i, transform);
  }
  parts[7].add(ribs);
  ribs.castShadow = true;
  const bare = mesh(9, gridGeo, lead);
  bare.position.set(last + 0.12, 1.35, 0);
  bare.name = "expanded-negative-grid";
  box(10, 0.07, 0.25, 0.28, last + 0.12, 2.39, -0.535, lead, 0.02);
  box(10, 0.12, 0.08, 0.35, last + 0.12, 2.52, -0.535, lead, 0.02);
  plate(11, last + 0.17, negative, parts[10], true);
  plate(12, last + 0.24, brown, parts[11], true);
  // External electron path is a diagram, not a representation of moving solid plates.
  const circuit = new T.Group();
  circuit.name = "external-electron-flow";
  group.add(circuit);
  const path = new T.CatmullRomCurve3([
    new T.Vector3(-1.85, 3.25, -0.69),
    new T.Vector3(-2.8, 3.9, 1.6),
    new T.Vector3(0, 4.05, 2),
    new T.Vector3(2.8, 3.9, 1.6),
    new T.Vector3(1.85, 3.25, 0.69),
  ]);
  const wire = automotiveMesh(
    new T.TubeGeometry(path, 64, 0.018, 6, false),
    new T.MeshBasicMaterial({ color: 0x4e809b }),
  );
  wire.userData.ignorePick = true;
  circuit.add(wire);
  const flowMat = new T.MeshBasicMaterial({ color: 0xffc35b });
  const dots = Array.from({ length: 7 }, () => {
    const dot = automotiveMesh(new T.SphereGeometry(0.045, 8, 6), flowMat);
    dot.userData.ignorePick = true;
    circuit.add(dot);
    return dot;
  });
  const finish = applyAutomotiveFinish(group);
  const selectedMaterials = parts.map((part) => {
    const copies = new Map<T.Material, T.Material>();
    part.traverse((o) => {
      if (o instanceof T.Mesh) {
        const clone = (m: T.Material) => {
          let copy = copies.get(m);
          if (!copy) {
            copy = m.clone();
            copies.set(m, copy);
          }
          return copy;
        };
        o.material = Array.isArray(o.material)
          ? o.material.map(clone)
          : clone(o.material);
      }
    });
    return [...copies.values()].filter(
      (m): m is T.MeshStandardMaterial => m instanceof T.MeshStandardMaterial,
    );
  });
  let highlighted = -1;
  const offsets = [
    [0, 2.6, 0],
    [0.1, 2.8, 0.15],
    [0, 1.95, 0],
    [0, 1.72, 0],
    [0, -0.15, 0],
    [0, 0.35, -0.08],
    [0, 0.95, 0],
    [1.1, 0.25, 0.15],
    [2.05, 0.2, 0.15],
    [2.8, 0.6, 0.15],
    [2.95, 0.1, 0.15],
    [4, 0.05, 0.15],
  ];
  function update(time: number, state: BatteryState) {
    const e = safe(state.explosion, 0, 1),
      t = Number.isFinite(time) ? time : 0;
    parts.forEach((p, i) => {
      const delta = offsets[i];
      p.position.set(delta[0] * e, delta[1] * e, delta[2] * e);
    });
    if (highlighted !== state.selected) {
      selectedMaterials.flat().forEach((m) => {
        m.emissive.setHex(0);
        m.emissiveIntensity = 0;
      });
      selectedMaterials[state.selected - 1]?.forEach((m) => {
        m.emissive.setHex(0x62321a);
        m.emissiveIntensity = 0.22;
      });
      highlighted = state.selected;
    }
    // Each component has its own material instances so selection never recolors a neighboring part.
    const cut = state.cutaway || e > 0.08;
    front.forEach((o) => (o.visible = !cut));
    cutSide.forEach((o) => (o.visible = !cut));
    circuit.visible = e < 0.08;
    dots.forEach((dot, i) => {
      const pos = (((t * 0.14 + i / dots.length) % 1) + 1) % 1;
      dot.position.copy(path.getPoint(state.mode === "charge" ? 1 - pos : pos));
    });
    group.updateMatrixWorld(true);
  }
  update(0, {
    explosion: 0,
    cutaway: true,
    selected: 6,
    mode: "discharge",
    automatic: false,
  });
  let disposed = false;
  return {
    group,
    parts,
    update,
    dispose() {
      if (disposed) return;
      disposed = true;
      const geometries = new Set<T.BufferGeometry>(),
        mats = new Set<T.Material>();
      group.traverse((o) => {
        if (o instanceof T.Mesh) {
          geometries.add(o.geometry);
          (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) =>
            mats.add(m),
          );
        }
      });
      geometries.forEach((g) => g.dispose());
      mats.forEach((m) => m.dispose());
      materials.forEach((m) => m.dispose());
      grain.dispose();
      finish.dispose();
    },
  };
}
