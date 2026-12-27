import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getStatements, type StatementView } from "@/lib/statements";
import {
  groupOrder,
  initialSelection,
  layoutField,
  moveSelection,
  summarize,
  type FieldLayout,
} from "@/components/home/evidence-field-layout";

const statements = getStatements();
const WIDTHS = [340, 720, 1200];

function allIds(layout: FieldLayout): string[] {
  return [
    ...layout.rows.flatMap((row) => row.marks.map((m) => m.id)),
    ...Object.values(layout.side).flat(),
  ];
}

describe("evidence field: layout", () => {
  for (const width of WIDTHS) {
    it(`places no two marks on top of each other at ${width} px`, () => {
      const layout = layoutField(statements, width);
      const g = layout.geometry;
      for (const row of layout.rows) {
        for (let i = 0; i < row.marks.length; i += 1) {
          for (let j = i + 1; j < row.marks.length; j += 1) {
            const a = row.marks[i]!;
            const b = row.marks[j]!;
            const apartX = Math.abs(a.x - b.x) >= g.markW + g.gap - 1e-9;
            const apartY = Math.abs(a.y - b.y) >= g.markH;
            assert.ok(apartX || apartY, `${a.id} and ${b.id} overlap at ${width}`);
          }
          const m = row.marks[i]!;
          assert.ok(m.x - g.markW / 2 >= 0 && m.x + g.markW / 2 <= width, "mark inside the width");
          assert.ok(m.y - g.markH / 2 >= 0 && m.y + g.markH / 2 <= row.height, "mark inside the row");
        }
      }
    });

    it(`places each statement one time at ${width} px`, () => {
      const ids = allIds(layoutField(statements, width));
      assert.equal(ids.length, statements.length);
      assert.equal(new Set(ids).size, statements.length);
    });
  }

  it("keeps the total of the groups equal to the input", () => {
    const summary = summarize(statements);
    const total = Object.values(summary.groups).reduce((a, b) => a + b, 0);
    assert.equal(total, statements.length);
    assert.equal(summary.zones.reduce((a, b) => a + b, 0), summary.scored);
    assert.ok(summary.yes + summary.no <= summary.scored);
  });

  it("does not change when the candidate ids change", () => {
    const renamed: StatementView[] = statements.map((s, i) => ({
      ...s,
      speaker: { ...s.speaker, id: `x${(i * 7) % 13}`, name: "Z", letter: "Q" },
    }));
    for (const width of WIDTHS) {
      assert.deepEqual(layoutField(renamed, width), layoutField(statements, width));
    }
    assert.deepEqual(layoutField([...statements].reverse(), 720), layoutField(statements, 720));
  });

  it("starts with a partial-evidence mark near the middle, and moves by keys", () => {
    const layout = layoutField(statements, 1200);
    const all = () => true;
    const first = initialSelection(layout, all);
    assert.ok(first && layout.rows[1]!.marks.some((m) => m.id === first));
    const order = groupOrder(layout);
    const right = moveSelection(order, first!, "right", all);
    assert.equal(moveSelection(order, right, "left", all), first);
    const up = moveSelection(order, first!, "up", all);
    assert.ok(order.high.includes(up));
  });
});
