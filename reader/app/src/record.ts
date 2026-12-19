// Dinleme kaydı türleri ve saf seçim mantığı (reader/player/listen.js ve extras.js ile aynı kurallar).
export type Sentence = {
  src: number | string; original?: number; offset: number; text: string; wording?: string; quote?: string; section?: string;
  s: number; e: number; times: (number | null)[]; qc?: { flags: string[]; sequence_error: number };
  delivery?: { support?: { refs?: number[] } }; spoken?: string; readingKind?: string; refs?: number[];
};
export type Note = { group: number; text: string; src: number[]; pages: number[]; kind?: string };
export type Group = {
  label: string; role?: string; extra?: boolean; items: Sentence[]; s: number; e: number;
  chapter?: { id: string; label: string; start: number; content: number; words: number }; index?: number; reading?: Note[];
};
export type Context = { text: string; parts: { page: number }[] };
export type Plan = {
  id: string; title: string; kind: string; edition?: string; fingerprint: string; audio: string; duration: number; base: string;
  groups: Group[]; contexts: Record<string, Context>; reading?: Note[]; recall?: [number, number, number][];
  chapters?: { id: string; label: string; start: number; content: number; end: number; words: number }[];
  audit?: unknown; summarySentences?: number; previous?: { fingerprint: string; map?: Record<string, number> };
};
export type Row = Sentence & { index: number; group: Group; groupIndex: number; cue: number; shown: string; citePage?: number };

export function flatten(plan: Plan): Row[] {
  const rows: Row[] = [];
  plan.groups.forEach((group, groupIndex) => {
    const start = rows.length;
    for (const s of group.items) {
      const first = group.chapter && group.index === 0 && rows.length === start;
      rows.push({ ...s, quote: s.text, shown: s.wording ?? s.text, index: rows.length, group, groupIndex, cue: first ? group.chapter!.start : s.s });
    }
  });
  return rows;
}

export const sameTitle = (g: Group) => g.chapter?.label.replace(/^\d+\.\s*/, "").toLowerCase() === g.label.toLowerCase();

// Geniş özette seçilen ama bu seste aynen geçmeyen ana metin alıntıları.
type Summary = {
  id: string; paras: { page: number }[][]; para_t0?: number[];
  coverage: { blocks: { title: string; kind: string; points?: { extract: number; text: string; offset?: number; status?: string; contextOnly?: boolean; comparison?: boolean; src: number[] }[] }[] };
};
export type Extra = { block: { title: string }; point: { text: string; status?: string; contextOnly?: boolean; src: number[] }; src: number; t: number | null; end: number | null; number: boolean; condition: boolean };
const contrast = /\b(?:if|unless|without|only|when|except|however|while|although|but|whereas|compared|limitations?|cannot|may not|does not|do not)\b/i;

export function missing(plan: Plan, summary: Summary): Extra[] {
  if (plan.id !== summary.id) throw Error("Belge değişmiş");
  const spoken = new Map<string, { start: number; end: number }[]>();
  for (const { items } of plan.groups)
    for (const { src, offset, text } of items) {
      const key = String(src);
      const source = plan.contexts[key].text;
      const spans = spoken.get(key) || [];
      const prev = spans.at(-1);
      if (prev && offset >= prev.end && !source.slice(prev.end, offset).trim()) prev.end = offset + text.length;
      else spans.push({ start: offset, end: offset + text.length });
      spoken.set(key, spans);
    }
  const result: Extra[] = [];
  for (const block of summary.coverage?.blocks ?? []) {
    if (block.kind !== "body") continue;
    for (const point of block.points || []) {
      if (point.comparison) continue;
      const { extract: src, text, offset } = point;
      if (!summary.paras[src]?.length) continue;
      const source = plan.contexts[String(src)]?.text;
      const start = offset ?? source?.indexOf(text) ?? -1;
      if (start >= 0 && source?.slice(start, start + text.length) === text && spoken.get(String(src))?.some((sp) => sp.start <= start && sp.end >= start + text.length)) continue;
      const t = summary.para_t0?.[src];
      const end = summary.para_t0?.[src + 1];
      const safe = point.status === "excerpt" && !point.contextOnly && Number.isFinite(t) && Number.isFinite(end) && t! >= 0 && end! > t! + 1 && end! - t! <= 180;
      result.push({ block, point, src, t: safe ? t! : null, end: safe ? end! : null, number: /\d/.test(text), condition: contrast.test(text) });
    }
  }
  return result;
}
