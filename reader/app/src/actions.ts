// Kayıt seçenekleri ve A2UI karar yüzeyi:
// bağlantılar HTML sayfaları yerine uygulama ekranlarına (expo-router) ve /output medya yollarına gider.
import { duration } from "./format";
import * as store from "./store";

export type Media = {
  id: string; title: string; kind: "paper" | "book"; questions: number; manual: number;
  summaryAudio?: string; summarySeconds?: number; audio?: string; seconds?: number; video?: string; videoSeconds?: number;
};
export type Track = { fingerprint?: string; duration: number; audio: string; words?: number; extra?: number; sections?: number };
export type Chapter = { id: string; label: string; start: number; content: number; end: number; words: number; fingerprint: string; audio: string };
export type Whole = Track & { title: string; id: string; chapters: Chapter[] };
export type Status = { phase?: string | null; current?: string | null; updated?: number | null; errors: number };
export type Library = { illustrated?: { id: string; title: string; duration: number }[]; rows: Media[]; whole?: Whole | null; topics: Record<string, Track>; listening: Record<string, Track>; deep: Record<string, Track>; status?: Status };
export type Screen = "listen" | "read" | "studio" | "lesson";
export type Route = { pathname: `/${Screen}`; params: Record<string, string> };
export type Choice = {
  key: string; group: "listen" | "read" | "video" | "studio"; label: string; seconds?: number;
  route?: Route; media?: string; inline?: boolean; download?: boolean;
};
export type Entry = { row: Media; track?: Track; route: Route; actions: Choice[]; index: number; at: number; updated: number; saved: boolean };

const go = (screen: Screen, params: Record<string, string | number | undefined>): Route => ({
  pathname: `/${screen}`,
  params: Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])),
});

export function routeKey(r: Route) {
  return r.pathname + "?" + new URLSearchParams(r.params).toString();
}

export function entry(data: Library, r: Media, index: number, saved: string[]): Entry {
  const whole = r.id === "whole" ? data.whole ?? undefined : undefined;
  const actions: Choice[] = [];
  const add = (key: string, group: Choice["group"], label: string, more: Partial<Choice>) => actions.push({ key, group, label, ...more });
  const reading = (notes?: string, full?: boolean) => go("read", { id: r.id, notes, full: full ? 1 : undefined });
  let track: Track | undefined;
  let route = reading();
  let at = 0;
  let updated = 0;
  const register = (key: string, label: string, t: Track | undefined, link: Route) => {
    if (!t) return;
    const fp = t.fingerprint;
    const pos = fp ? store.get("listen:pos:" + fp, 0) : 0;
    const time = fp ? store.get("listen:time:pos:" + fp, 0) : 0;
    const valid = Number.isFinite(pos) && pos > 0 && pos < t.duration - 1;
    if (!track || (valid && time > updated)) {
      track = t;
      route = link;
      at = valid ? pos : 0;
      updated = valid ? time : 0;
    }
    add(key, "listen", label + " · " + duration(t.duration), { route: link, seconds: t.duration });
  };
  if (whole) {
    register("topics", "Kapsamlı özet", whole, go("listen", { id: "whole" }));
    add("download", "listen", "Ses dosyasını indir", { media: "/output/updated/" + whole.audio, download: true });
    add("text", "read", "Özeti aç", { route: go("listen", { id: "whole" }) });
  } else {
    register("topics", "Kapsamlı özet", data.topics[r.id], go("listen", { id: r.id, edition: "topics" }));
    register("quick", "Akıcı dinle", data.listening[r.id], go("listen", { id: r.id }));
    if (data.deep[r.id]?.extra) register("deep", "Derin dinle", data.deep[r.id], go("listen", { id: r.id, edition: "deep" }));
    if (r.summaryAudio) add("brief", "listen", "Kısa ses · " + duration(r.summarySeconds), { media: "/output/" + r.summaryAudio, inline: true, seconds: r.summarySeconds });
    if (r.audio) add("full", "listen", "Tam ses · " + duration(r.seconds), { media: "/output/" + r.audio, inline: true, seconds: r.seconds });
    add("detail", "read", "Geniş özet", { route: reading("detail") });
    add("short", "read", "Kısa özet", { route: reading("short") });
    add("document", "read", "Tam metin ve sayfalar", { route: reading(undefined, true) });
    if (data.topics[r.id] && r.kind === "paper") add("lesson", "video", "Makaleyi görsel anlatımla izle", { route: go("lesson", { id: r.id }) });
    if (r.video) add("movie", "video", "Tam metin videosu · " + duration(r.videoSeconds), { media: "/output/" + r.video });
  }
  if (track) {
    const chapter = whole?.chapters.filter((c) => c.start <= at).at(-1);
    const edition = whole || route.params.edition === "topics" ? "topics" : route.params.edition === "deep" ? "deep" : "listen";
    if (!whole || chapter?.id) {
      const doc = chapter?.id ?? r.id;
      add("studio", "studio", "Görsel stüdyoyu aç", { route: go("studio", { id: doc, edition, t: Math.max(0, at - (chapter?.content ?? 0)) }) });
    }
  }
  return { row: r, index, track, route, at, updated, actions, saved: saved.includes(r.id) };
}

// Yalnızca yerel katalog bağlantı üretir. Karar grafiği izinli eylem anahtarlarından birini seçer.
export function menu(item: Entry) {
  const { actions, at, route } = item;
  const current = actions.find((a) => a.route && routeKey(a.route) === routeKey(route))?.key ?? "";
  const groups = Array.from(new Set(actions.map((a) => a.group)));
  const labels = { listen: "Dinle", read: "Oku", video: "Video", studio: "Üret" };
  const inputs: Record<string, object> = {
    selection: { type: "list", source: "/selection" },
    progress: { type: "number", source: "/progress" },
    lastEdition: { type: "string", source: "/lastEdition" },
  };
  const decisions: Record<string, object> = {};
  const model: Record<string, unknown> = { selection: [groups[0]], progress: at, lastEdition: current };
  const components: Record<string, unknown>[] = [];
  const children = ["rules", "tabs"];
  const decide = (name: string) => ({ "@call": "decide", args: { name } });
  for (const group of groups) {
    decisions[group + "Mode"] = { expression: "if count(selection) = 0 then " + String(group === groups[0]) + ' else selection[1] = "' + group + '"' };
  }
  const order = actions.filter((a) => a.group === "listen" && !a.download);
  const fields = order.map((a) => "fits_" + a.key);
  inputs.shortOnly = { type: "boolean", source: "/shortOnly", default: false };
  model.shortOnly = false;
  order.forEach((a, i) => {
    const field = "seconds_" + a.key;
    inputs[field] = { type: "number", source: "/" + field };
    model[field] = a.seconds ?? -1;
    decisions[fields[i]] = { expression: "shortOnly = false or (" + field + " > 0 and " + field + " <= 600)" };
    decisions["offer_" + a.key] = { expression: "listenMode and " + fields[i] };
  });
  if (order.length) {
    const rules = order.flatMap((a, i) => [{ when: ["> 0", '"' + a.key + '"', ...fields.map((_, j) => (i === j ? "true" : "-"))], then: ['"' + a.key + '"'] }]);
    order.forEach((a, i) => rules.push({ when: ["-", "-", ...fields.map((_, j) => (i === j ? "true" : "-"))], then: ['"' + a.key + '"'] }));
    rules.push({ when: ["-", "-", ...fields.map(() => "-")], then: ['""'] });
    decisions.suggested = { table: { hitPolicy: "FIRST", inputs: ["progress", "lastEdition", ...fields].map((expression) => ({ expression })), outputs: [{ name: "format" }], rules } };
    decisions.canResume = { expression: "listenMode and progress > 0 and suggested = lastEdition" };
    decisions.noMatch = { expression: 'listenMode and suggested = ""' };
    if (order.length > 1) {
      children.push("toggleIf", "nothingIf");
      components.push(
        { id: "toggleIf", component: "Show", when: decide("listenMode"), child: "toggle" },
        { id: "toggle", component: "Switch", label: "10 dakika veya daha kısa", value: { "@path": "/shortOnly" } },
        { id: "nothingIf", component: "Show", when: decide("noMatch"), child: "nothing" },
        { id: "nothing", component: "Text", text: "Bu süreye uyan kayıt yok. Tümünü görmek için süre filtresini kapat." },
      );
    }
    children.push("resumeIf");
    components.push(
      { id: "resumeIf", component: "Show", when: decide("canResume"), child: "resume" },
      { id: "resume", component: "Button", variant: "primary", icon: "play", child: "resumeLabel", action: { event: { name: "open", context: { key: decide("suggested") } } } },
      { id: "resumeLabel", component: "Text", text: "Kaldığın yerden devam et" },
    );
  }
  for (const a of actions) {
    const id = "link_" + a.key;
    children.push(id + "If");
    const visible = a.group === "listen" && !a.download ? "offer_" + a.key : a.group + "Mode";
    components.push(
      { id: id + "If", component: "Show", when: decide(visible), child: id },
      {
        id, component: "Button", variant: "secondary",
        icon: a.download ? "download" : a.group === "listen" ? "play" : a.group === "video" ? "visibility" : "arrowForward",
        child: id + "Label", action: { event: { name: "open", context: { key: a.key } } },
      },
      { id: id + "Label", component: "Text", text: a.label },
    );
  }
  components.unshift(
    { id: "root", component: "Column", gap: "sm", children },
    { id: "rules", component: "Decisions", graph: { inputs, decisions } },
    { id: "tabs", component: "ChoicePicker", displayStyle: "chips", variant: "singleSelection", label: "Seçenekler", options: groups.map((value) => ({ value, label: labels[value] })), value: { "@path": "/selection" } },
  );
  return { version: "1.0", createSurface: { surfaceId: "editions", catalogId: "urn:kit:a2ui:catalog:v1", components, dataModel: model } };
}
