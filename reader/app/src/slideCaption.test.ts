import test from "node:test";
import assert from "node:assert/strict";
import { slideCaption } from "./slideCaption.ts";

test("slide groups preserve Turkish text and absolute word offsets", () => {
  const text = "Önce ortalamayı çıkar, ardından her sayıyı ölçekle. Sonra karşılaştır.";
  const parts = new Set<string>();
  for (const word of text.matchAll(/\S+/g)) {
    const { start, text: group } = slideCaption(text, word.index!, 30);
    parts.add(group);
    assert.ok(group.slice(word.index! - start).startsWith(word[0]));
    assert.ok(group.length <= 30);
  }
  assert.equal([...parts].join(" "), text);
  assert.equal([...parts][0], "Önce ortalamayı çıkar,");
});

test("no clipping inside a long symbol and no early switch at spaces", () => {
  assert.equal(slideCaption("RMSNorm(x)  ve", 11, 6).text, "RMSNorm(x)");
  assert.equal(slideCaption("RMSNorm(x)  ve", 12, 6).text, "ve");
});
