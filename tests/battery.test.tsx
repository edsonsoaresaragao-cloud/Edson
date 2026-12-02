import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as T from "three";
import { buildBatteryModel } from "../src/lib/battery-model";
import {
  batteryParts,
  batteryImage,
  initialBatteryState,
  filterBatteryParts,
} from "../src/lib/battery-parts";
import { BatteryExplorer } from "../src/components/battery-explorer";
test("12 numbered battery components retain distinct images and complete functions", () => {
  assert.deepEqual(
    batteryParts.map((p) => p.id),
    Array.from({ length: 12 }, (_, i) => i + 1),
  );
  const hashes = new Set<string>();
  for (const part of batteryParts) {
    assert.ok(part.description.length > 90);
    assert.ok(part.detail.length > 70);
    assert.ok(part.inspection.length > 60);
    const image = readFileSync("public" + batteryImage(part.id));
    assert.equal(image.subarray(1, 4).toString(), "PNG");
    assert.equal(image.readUInt32BE(16), 640);
    assert.equal(image.readUInt32BE(20), 640);
    hashes.add(createHash("sha256").update(image).digest("hex"));
  }
  assert.equal(hashes.size, 12);
  assert.equal(filterBatteryParts("9").length, 1);
  assert.equal(filterBatteryParts("9")[0].id, 9);
  assert.equal(filterBatteryParts("magico")[0].id, 2);
  assert.equal(filterBatteryParts("", "Placas").length, 3);
  assert.deepEqual(filterBatteryParts("nonexistent"), []);
});
test("battery geometry has six cell banks, porous grid apertures and rounded case details", () => {
  const model = buildBatteryModel();
  try {
    assert.equal(model.parts.length, 12);
    for (const part of model.parts) {
      let count = 0;
      part.traverse((o) => {
        if (o instanceof T.Mesh) {
          count++;
          assert.ok(
            [...o.geometry.attributes.position.array].every(Number.isFinite),
          );
        }
      });
      assert.ok(count > 0, part.name);
    }
    for (let i = 1; i <= 6; i++)
      assert.ok(model.group.getObjectByName("cell-stack-" + i));
    const grid = model.group.getObjectByName(
      "expanded-negative-grid",
    ) as T.Mesh<T.ExtrudeGeometry>;
    assert.ok((grid.geometry.parameters.shapes as T.Shape).holes.length > 500);
    assert.ok(model.group.getObjectByName("positive-active-mass"));
    assert.ok(model.group.getObjectByName("negative-active-mass"));
  } finally {
    model.dispose();
  }
});
test("explosion separates the layers, selection affects only one group, and current reverses", () => {
  const model = buildBatteryModel();
  try {
    const s = { ...initialBatteryState, explosion: 0, cutaway: false };
    model.update(1, s);
    const box = new T.Box3().setFromObject(model.parts[11]);
    const center = box.getCenter(new T.Vector3());
    const flow = model.group.getObjectByName("external-electron-flow")!;
    assert.equal(flow.visible, true);
    const dot = flow.children[1].position.clone();
    model.update(1, { ...s, mode: "charge" });
    assert.ok(flow.children[1].position.distanceTo(dot) > 0.5);
    model.update(1, { ...s, explosion: 1, selected: 12 });
    assert.equal(flow.visible, false);
    const exploded = new T.Box3()
      .setFromObject(model.parts[11])
      .getCenter(new T.Vector3());
    assert.ok(exploded.x - center.x > 3.5);
    assert.ok(model.parts[0].position.y > model.parts[3].position.y);
    const activeMaterials = (part: T.Group) => {
      const values: T.MeshStandardMaterial[] = [];
      part.traverse((o) => {
        if (o instanceof T.Mesh) {
          const m = o.material;
          if (m instanceof T.MeshStandardMaterial) values.push(m);
        }
      });
      return values;
    };
    assert.ok(
      activeMaterials(model.parts[11]).some((m) => m.emissiveIntensity > 0),
    );
    assert.ok(
      activeMaterials(model.parts[10]).every((m) => m.emissiveIntensity === 0),
    );
    for (const explosion of [-5, 0, 0.5, 1, 5, NaN]) {
      model.update(2, { ...s, explosion });
      model.group.traverse((o) =>
        assert.ok(o.matrixWorld.elements.every(Number.isFinite)),
      );
    }
  } finally {
    model.dispose();
    model.dispose();
  }
});
test("SSR delivers all component cards, narration controls and a fallback without WebGL", () => {
  const html = renderToStaticMarkup(createElement(BatteryExplorer));
  assert.equal((html.match(/class="battery-card"/g) || []).length, 12);
  for (const p of batteryParts) assert.ok(html.includes(p.name));
  assert.ok(html.includes("Falar ao selecionar"));
  assert.ok(html.includes("Ouvir peça novamente"));
  assert.ok(html.includes("Vista explodida"));
  assert.ok(html.includes("Animar montagem"));
  assert.ok(html.includes("Não abra uma bateria real"));
  assert.ok(html.includes("/images/battery/overview.png"));
});
