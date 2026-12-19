// Saf yardımcıların birim testleri: `pnpm test` (Node 22, --experimental-strip-types).
import { test } from "node:test";
import assert from "node:assert/strict";
import { clock, duration, fold, locate, parts } from "./format.ts";
import { flatten, missing, sameTitle, type Plan } from "./record.ts";
import { questions, storySurface, type Story } from "./story.ts";

test("süre ve saat biçimleri eski oynatıcıyla aynı", () => {
  assert.equal(duration(42.2), "43 sn");
  assert.equal(duration(125), "2 dk");
  assert.equal(duration(3725), "1 sa 2 dk");
  assert.equal(clock(65.9), "1:05");
  assert.equal(clock(3723), "1:02:03");
  assert.deepEqual(parts("Attention Is All You Need (Vaswani et al., 2017)"), ["Attention Is All You Need", "Vaswani et al. · 2017"]);
  assert.deepEqual(parts("Thinking, Fast and Slow"), ["Thinking, Fast and Slow", ""]);
  assert.equal(fold("Işık ÇAĞI"), "isik cagi");
});

test("locate t anındaki öğeyi bulur, bölüm girişinde cue kullanır", () => {
  const items = [{ s: 0 }, { s: 5, cue: 3 }, { s: 9 }];
  assert.equal(locate(items, -1), 0);
  assert.equal(locate(items, 2.9), 0);
  assert.equal(locate(items, 3), 1);
  assert.equal(locate(items, 8.99), 1);
  assert.equal(locate(items, 8.999), 2); // 2 ms tolerans
  assert.equal(locate(items, 100), 2);
});

const sentence = (src: number, offset: number, text: string, s: number) => ({ src, offset, text, s, e: s + 2, times: [] });
const plan: Plan = {
  id: "p1", title: "T", kind: "paper", fingerprint: "f", audio: "a.m4a", duration: 10, base: "updated/p1/",
  contexts: { "0": { text: "Alpha beta. Gamma delta.", parts: [{ page: 1 }] }, "1": { text: "If x then y. Only 3 left.", parts: [{ page: 2 }] } },
  groups: [
    { label: "1. Intro", s: 0, e: 4, index: 0, chapter: { id: "c1", label: "1. Intro", start: 0.5, content: 1, words: 4 }, items: [sentence(0, 0, "Alpha beta.", 1), sentence(0, 12, "Gamma delta.", 3)] },
    { label: "Results", s: 5, e: 7, items: [sentence(1, 0, "If x then y.", 5)] },
  ],
};

test("flatten satırları sıralar, bölüm girişini cue olarak işaretler", () => {
  const rows = flatten(plan);
  assert.deepEqual(rows.map((r) => [r.index, r.groupIndex, r.cue]), [[0, 0, 0.5], [1, 0, 3], [2, 1, 5]]);
  assert.equal(rows[0].shown, "Alpha beta.");
  assert.equal(sameTitle(plan.groups[0]), false);
  assert.equal(sameTitle({ ...plan.groups[0], label: "Intro" }), true);
});

test("missing yalnızca seste geçmeyen ana metin alıntılarını döndürür", () => {
  const summary = {
    id: "p1", paras: [[{ page: 1 }], [{ page: 2 }]], para_t0: [0, 20, 40],
    coverage: { blocks: [
      { title: "Body", kind: "body", points: [
        { extract: 0, text: "Alpha beta. Gamma delta.", status: "excerpt", src: [0] },
        { extract: 1, text: "Only 3 left.", status: "excerpt", src: [1] },
        { extract: 1, text: "If x then y.", status: "excerpt", src: [1] },
      ] },
      { title: "Appendix", kind: "appendix", points: [{ extract: 1, text: "Only 3 left.", src: [1] }] },
    ] },
  };
  const extras = missing(plan, summary);
  assert.equal(extras.length, 1);
  assert.equal(extras[0].point.text, "Only 3 left.");
  assert.deepEqual([extras[0].t, extras[0].end, extras[0].number, extras[0].condition], [20, 40, true, true]);
  assert.throws(() => missing(plan, { ...summary, id: "other" }));
});

test("stüdyo soruları ve A2UI yüzeyi sahnelerden üretilir", () => {
  const story: Story = { image: "a", video: null, style: "sequence", layout: "sequence", scenes: [{ phrase: "One", icon: "", fallback: false }, { phrase: "Two", icon: "", fallback: false }], lines: [{ start: 1, text: "One word.", src: 0 }, { start: 3, text: "Two words.", src: 0 }] };
  const [q] = questions(story);
  assert.equal(q.prompt, "_____ word.");
  assert.equal(questions({ ...story, scenes: story.scenes.slice(0, 1) }).length, 0);
  const surface = JSON.stringify(storySurface(story));
  assert.match(surface, /createSurface/);
});
