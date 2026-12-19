// Okuma: kaynak bağlantılı özetler, kapsam denetimi, sayfa görüntülü tam metin ve alıştırma.
import {
  Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Input, Label, Spinner, Switch, Text,
} from "@kit/ui-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronDown, ChevronLeft, ChevronRight, GraduationCap, Headphones, History, LocateFixed } from "lucide-react-native";
import * as React from "react";
import { Image, Pressable, ScrollView, View, type LayoutChangeEvent } from "react-native";
import tokens from "../src/illustration.tokens.json";
import type { Library } from "../src/actions";
import { clock, fold, number } from "../src/format";
import { media, useJson } from "../src/server";
import * as store from "../src/store";
import { Track, type TrackControl } from "../src/track";
import { AppBar, Notice, Picker, Segments, Wrap } from "../src/ui";

type Box = [number, number, number, number];
type Para = { page: number; boxes: Box[] }[];
type Sentence = { text: string; s?: number; e?: number; src?: number[]; status?: string; question?: string; brief?: string; around?: { before?: string; after?: string }; contextOnly?: boolean; parts?: unknown; revision?: { quote: string }; extract?: number; offset?: number; supplement?: boolean; reason?: string };
type Block = { title: string; kind: string; pages: number[]; short: number[]; points?: (Sentence & { match?: string; sentence?: number })[] };
type Summary = {
  id: string; title: string; method?: string; words: number; audio?: string; duration?: number;
  sections: { title: string; s?: number; sentences: Sentence[] }[]; paras: Para[]; questions?: { prompt: string; answer: string; src: number; title: string }[];
  coverage?: { blocks: Block[]; stats: Record<"body" | "appendix", { total: number; short: number; expanded: number }>; matches: Record<string, number>; excluded: string[]; writer?: string; refinement?: { checked: number; before: number; remaining: number; added: number; clarified: number; restored?: number } };
};
type Word = { t: string; x0: number; y0: number; x1: number; y1: number; s?: number; e?: number; line: number; sent?: number };
type Book = { title: string; audio?: string; duration?: number; pages: { image: string; width: number; height: number; words: Word[] }[]; sections?: { title: string; level: number; s: number }[]; asides?: { type: string; label: string; s: number; e: number }[] };
type TopicText = { words: number; goals: number; review: string[]; groups: { label: string; items: Sentence[] }[]; reading: { group: number; text: string; src: number[]; kind?: string }[] };
type Reading = { id: string; book: Book | null; bookBase: string | null; summary: Summary | null; summaryBase: string | null; topicText: TopicText | null; extract: unknown;
  variant?: "local" | "edited" | null; variants?: ("local" | "edited")[]; original?: boolean; hasOriginal?: boolean };
type Tab = "topics" | "short" | "detail" | "audit" | "full" | "practice";
const ASIDES: Record<string, string> = { fn: "Dipnotlar", fig: "Şekil yazıları", tab: "Tablo yazıları", auth: "Yazar adları", sur: "Kurum ve unvanlar", cite: "Atıflar", ref: "Kaynakça" };

export default function ReadScreen() {
  const params = useLocalSearchParams<{ id?: string; notes?: string; full?: string; src?: string; page?: string; summary?: string; local?: string; original?: string }>();
  const lib = useJson<Library>("/api/v1/library");
  const id = params.id || lib.data?.rows[0]?.id;
  // Eski oynatıcı adresleri: local=1 otomatik özeti, original=1 güncellemeden önceki kayıtları açar.
  const variant = params.summary === "edited" || params.summary === "local" ? params.summary : params.local === "1" ? "local" : store.get<string>("read:summary", "auto");
  const original = params.original === "1";
  const query = new URLSearchParams({ ...(variant !== "auto" ? { summary: variant } : {}), ...(original ? { original: "1" } : {}) }).toString();
  const { data, error } = useJson<Reading>(id ? "/api/v1/reading/" + encodeURIComponent(id) + (query ? "?" + query : "") : null);
  const tabs = React.useMemo(() => {
    if (!data) return [] as [Tab, string][];
    const t: [Tab, string][] = [];
    if (data.topicText) t.push(["topics", "Kapsamlı özet"]);
    if (data.summary) t.push(["short", "Kısa özet"]);
    if (data.summary?.coverage) t.push(["detail", "Geniş özet"], ["audit", "Kapsam"]);
    if (data.book?.pages.length) t.push(["full", "Tam metin"]);
    if (data.summary?.questions?.length) t.push(["practice", "Çalış"]);
    return t;
  }, [data]);
  const wanted: Tab | undefined = params.full === "1" || params.src ? "full" : (params.notes as Tab | undefined);
  const [tab, setTab] = React.useState<Tab>();
  const current: Tab | undefined = tab ?? (tabs.find(([t]) => t === wanted)?.[0] ?? tabs.find(([t]) => t === "topics" || t === "detail")?.[0] ?? tabs[0]?.[0]);
  const [audio, setAudio] = React.useState<{ kind: "summary" | "full"; start: number; play: boolean }>();
  const [time, setTime] = React.useState(0);
  const [playing, setPlaying] = React.useState(false);
  const [focus, setFocus] = React.useState<{ src?: number; page?: number }>(() => ({ src: params.src ? Number(params.src) : undefined, page: params.page ? Number(params.page) : undefined }));
  const control = React.useRef<TrackControl>(null);
  const title = data?.summary?.title ?? data?.book?.title ?? lib.data?.rows.find((r) => r.id === id)?.title ?? "";
  const listenable = !!lib.data?.listening[id ?? ""] || !!lib.data?.topics[id ?? ""];

  function listenSummary(at: number) {
    if (audio?.kind === "summary") control.current?.seek(at, true);
    else setAudio({ kind: "summary", start: at, play: true });
  }
  function showSource(src: number) {
    // Negatif değer yalnızca bir sayfayı gösterir: -1 - sayfa.
    setFocus(src < 0 ? { page: -1 - src } : { src, page: data?.summary?.paras[src]?.[0]?.page });
    setTab("full");
  }
  if (error) return <Failure message="Okuma verisi açılamadı." />;
  if (!data || !current) return <Loading />;
  const s = data.summary;
  const trackSrc = audio?.kind === "summary" ? s?.audio && data.summaryBase + s.audio : data.book?.audio && data.bookBase + data.book.audio;
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/" title={title}>
        {listenable && (
          <Button variant="ghost" size="sm" onPress={() => router.push({ pathname: "/listen", params: { id: id!, ...(lib.data?.topics[id!] ? { edition: "topics" } : {}) } })}>
            <Icon as={Headphones} /><Text className="hidden sm:flex">Dinle</Text>
          </Button>
        )}
      </AppBar>
      <ScrollView className="flex-1" contentContainerClassName="pb-10">
        <Wrap className="gap-4 pt-4">
          <Text role="heading" aria-level={1} variant="h1">{title}</Text>
          {(data.variants?.length ?? 0) > 1 || data.hasOriginal || data.original ? (
            <View className="flex-row flex-wrap items-center gap-2">
              {(data.variants?.length ?? 0) > 1 && data.variant && (
                <Segments label="Özet sürümü" value={data.variant} options={[["local", "Otomatik özet"], ["edited", "Düzenlenmiş özet"]] as const}
                  onChange={(v) => { store.set("read:summary", v); router.setParams({ summary: v, local: undefined }); }} />
              )}
              {(data.hasOriginal || data.original) && (
                <Button variant={data.original ? "secondary" : "ghost"} size="sm" aria-pressed={!!data.original}
                  onPress={() => router.setParams({ original: data.original ? undefined : "1" })}>
                  <Icon as={History} /><Text>{data.original ? "Güncel sürüme dön" : "Önceki sürüm"}</Text>
                </Button>
              )}
            </View>
          ) : null}
          {data.original && <Notice tone="warning">Güncellemeden önceki kayıtlar gösteriliyor. Kapsamlı özet ve son düzeltmeler bu sürümde yok.</Notice>}
          <Segments label="Görünüm" value={current} options={tabs} onChange={(t) => setTab(t)} />
          {current === "topics" && data.topicText && <Topics text={data.topicText} summary={s} showSource={showSource} />}
          {current === "short" && s && <Short summary={s} listen={listenSummary} showSource={showSource} audit={() => setTab("audit")} active={audio?.kind === "summary" ? time : -1} />}
          {current === "detail" && s?.coverage && <Detail summary={s} listen={listenSummary} showSource={showSource} />}
          {current === "audit" && s?.coverage && <Audit summary={s} open={(i) => { setTab("detail"); void i; }} showSource={showSource} />}
          {current === "full" && data.book && (
            <Pages book={data.book} base={data.bookBase!} summary={s} focus={focus} setFocus={setFocus} time={audio?.kind === "summary" ? -1 : time} playing={playing}
              listen={(t) => { if (audio?.kind !== "summary" && control.current) control.current.seek(t, true); else setAudio({ kind: "full", start: t, play: true }); }} />
          )}
          {current === "practice" && s?.questions && <Practice questions={s.questions} showSource={showSource} />}
        </Wrap>
      </ScrollView>
      {(audio || (current === "full" && data.book?.audio)) && trackSrc ? (
        <Track
          key={trackSrc}
          src={trackSrc}
          label={audio?.kind === "summary" ? "Kısa özet sesi" : "Tam metin sesi"}
          start={audio?.start ?? 0}
          autoplay={!!audio?.play}
          positionKey={audio?.kind === "summary" ? "sumpos:" + data.id : "pos:" + data.id}
          control={control}
          onTime={(t, p) => { setTime(t); setPlaying(p); }}
          onClose={audio ? () => setAudio(undefined) : undefined}
        >
          {audio?.kind === "summary" && s && <SummaryLine summary={s} time={time} />}
        </Track>
      ) : null}
    </View>
  );
}

function Loading() {
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/" />
      <Wrap className="flex-row items-center gap-2 py-6"><Spinner /><Text role="status">Metin açılıyor…</Text></Wrap>
    </View>
  );
}
function Failure({ message }: { message: string }) {
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/" />
      <Wrap className="gap-3 py-6"><Notice tone="negative">{message}</Notice><Button className="self-start" onPress={() => router.replace("/")}><Text>Kütüphaneye dön</Text></Button></Wrap>
    </View>
  );
}

/** Kısa özet sesinde okunan cümle ve kelimesi. */
function SummaryLine({ summary, time }: { summary: Summary; time: number }) {
  const sentences = summary.sections.flatMap((x) => x.sentences) as (Sentence & { words?: { t: string; s: number; e: number }[] })[];
  const sentence = sentences.filter((x) => (x.s ?? Infinity) <= time + 0.002).at(-1);
  if (!sentence) return null;
  return (
    <Text numberOfLines={3} className="text-reading">
      {(sentence.words ?? [{ t: sentence.text, s: 0, e: 0 }]).map((w, i) => (
        <Text key={i} className={"text-reading " + (w.s <= time && time < w.e ? "bg-brand-subtle" : "")}>{(i ? " " : "") + w.t}</Text>
      ))}
    </Text>
  );
}

function statusLine(s: Sentence) {
  return s.status === "conflict" ? "Kaynaklarda çelişen bilgi var" : s.status === "review" ? "Kaynakla karşılaştırılmalı" : s.status === "excerpt" ? "Kaynaktan alıntı" : "Kaynak bağlantısı";
}

function NoteCard({ s, extra = false, summary, listen, showSource }: { s: Sentence; extra?: boolean; summary?: Summary | null; listen?: (t: number) => void; showSource: (src: number) => void }) {
  const alert = s.status === "review" || s.status === "conflict";
  const shown = extra && !alert && s.brief ? s.brief : s.text;
  const sources = [...new Set(s.src ?? (s.extract !== undefined ? [s.extract] : []))];
  return (
    <View className="gap-2 rounded-md border border-line bg-surface-1 p-3">
      {s.status === "comparison" && <Text className="font-semibold text-on-surface-warning">Kaynakta farklı sonuçlar var.</Text>}
      {s.status === "brief" && <Text variant="caption">Yerel modelin açıklaması</Text>}
      {s.status === "restored" && <Text variant="caption">PDF metninde düzeltilen sözcük</Text>}
      {s.contextOnly && <Text variant="caption">Denklemin açıklaması · Formül için kaynak sayfasını aç.</Text>}
      {s.question && <Text variant="caption">{s.question}</Text>}
      {extra && s.supplement && !alert && <Text variant="caption">{({ condition: "Ek koşul veya karşılaştırma", measurement: "Ek ölçüm", example: "Örneğin bağlamı" } as Record<string, string>)[s.reason ?? ""] || "Kaynakta bulunan ek bilgi"}</Text>}
      {alert && <Text className="font-semibold text-on-surface-warning">{statusLine(s)}</Text>}
      {extra && s.around?.before && <Text className="border-l-2 border-line pl-2 text-on-surface-subtle text-reading">{s.around.before}</Text>}
      <Text className="text-reading">{shown}</Text>
      {extra && s.around?.after && <Text className="border-l-2 border-line pl-2 text-on-surface-subtle text-reading">{s.around.after}</Text>}
      <View className="flex-row flex-wrap gap-1">
        {sources.map((src) => {
          const page = summary?.paras[src]?.[0]?.page;
          return <Button key={src} variant="link" size="sm" onPress={() => showSource(src)}><Text>{page !== undefined ? "Kaynak · s. " + (page + 1) : "Kaynak paragrafı " + (src + 1)}</Text></Button>;
        })}
        {listen && Number.isFinite(s.s) && <Button variant="secondary" size="sm" onPress={() => listen(s.s!)}><Icon as={Headphones} /><Text>Buradan dinle</Text></Button>}
      </View>
      {shown !== s.text && (
        <Collapsible>
          <CollapsibleTrigger asChild><Button variant="ghost" size="sm" className="self-start"><Icon as={ChevronDown} /><Text>Alıntıyla karşılaştır</Text></Button></CollapsibleTrigger>
          <CollapsibleContent><Text className="text-reading text-on-surface-subtle">{s.text}</Text></CollapsibleContent>
        </Collapsible>
      )}
    </View>
  );
}

function Topics({ text, summary, showSource }: { text: TopicText; summary: Summary | null; showSource: (src: number) => void }) {
  return (
    <View className="gap-3">
      <Text variant="caption">{number(text.words) + " kelime · " + text.goals + " kaynak ifadesi denetlendi. Ek okuma notları kelime sayısına dahil değil."}</Text>
      {text.review.length > 0 && <Notice tone="warning">{"Sayfalarda gözden geçirilecek bölümler · " + text.review.join(", ")}</Notice>}
      {text.groups.map((g, index) => {
        const notes = text.reading.filter((n) => n.group === index);
        const last = index === text.groups.length - 1;
        const extra = notes.length > 0 && (
          <View className="gap-2">
            <Text variant="label">Ek okuma notları</Text>
            {notes.map((n, i) => <NoteCard key={i} s={{ text: n.text, src: n.src, status: n.kind === "conflict" ? "comparison" : undefined }} summary={summary} showSource={showSource} />)}
          </View>
        );
        return (
          <View key={index} className="gap-2">
            <Text role="heading" aria-level={2} variant="h2">{g.label}</Text>
            {last && extra}
            {g.items.map((item, i) => <NoteCard key={i} s={item} summary={summary} showSource={showSource} />)}
            {!last && extra}
          </View>
        );
      })}
    </View>
  );
}

function Short({ summary, listen, showSource, audit, active }: { summary: Summary; listen: (t: number) => void; showSource: (src: number) => void; audit: () => void; active: number }) {
  const st = summary.coverage?.stats.body;
  const all = summary.sections.flatMap((x) => x.sentences);
  const warning = all.findIndex((x) => x.status === "review" || x.status === "conflict");
  return (
    <View className="gap-3">
      <Text variant="caption">{summary.words + " kelime · " + (summary.method?.includes("excerpts") ? "Kaynak metinden seçilen cümleler" : "Kaynak bağlantılı özet")}</Text>
      {st && (
        <View className="flex-row flex-wrap items-center gap-2">
          <Text>{"Ana metnin " + st.total + " bölümünden " + st.short + " tanesine bağlantı var."}</Text>
          <Button variant="link" onPress={audit}><Text>Kapsamı incele</Text></Button>
        </View>
      )}
      {warning >= 0 && <Notice tone="warning">Bazı cümleler kaynakla karşılaştırılmalı. Turuncu uyarılı kartlara bak.</Notice>}
      {summary.audio && <Button className="self-start" onPress={() => listen(0)}><Icon as={Headphones} /><Text>Kısa özeti dinle</Text></Button>}
      {summary.sections.map((sec, i) => (
        <View key={i} className="gap-2">
          <Text role="heading" aria-level={2} variant="h2">{sec.title || "Kısım " + (i + 1)}</Text>
          {sec.sentences.map((x, j) => (
            <View key={j} className={active >= 0 && (x.s ?? Infinity) <= active && active < (x.e ?? -1) ? "rounded-md bg-selected" : ""}>
              <NoteCard s={x} summary={summary} listen={summary.audio ? listen : undefined} showSource={showSource} />
            </View>
          ))}
        </View>
      ))}
    </View>
  );
}

function Detail({ summary, listen, showSource }: { summary: Summary; listen: (t: number) => void; showSource: (src: number) => void }) {
  const report = summary.coverage!;
  const rows = summary.sections.flatMap((x) => x.sentences);
  const used = new Set<number>();
  let appendix = false;
  const blocks = report.blocks.map((b, i) => {
    const cards: Sentence[] = [];
    for (const j of b.short) {
      if (used.has(j)) continue;
      used.add(j);
      const p = b.points?.find((p) => p.match === "exact" && p.sentence === j);
      cards.push({ ...rows[j], question: p?.question, brief: p?.brief, around: p?.around, offset: p?.offset, revision: p?.revision });
    }
    cards.push(...(b.points || []).filter((p) => p.match !== "exact"));
    const pos = (p: Sentence) => p.extract ?? p.src?.[0] ?? Infinity;
    cards.sort((a, c) => pos(a) - pos(c) || (a.offset ?? 0) - (c.offset ?? 0));
    const startAppendix = !appendix && b.kind === "appendix";
    if (startAppendix) appendix = true;
    const first = b.pages[0] + 1;
    const last = b.pages[b.pages.length - 1] + 1;
    return (
      <View key={i} className="gap-2">
        {startAppendix && <Text role="heading" aria-level={2} variant="h2">Ekler</Text>}
        <View className="flex-row flex-wrap items-center justify-between gap-2">
          <Text role="heading" aria-level={3} variant="h3" className="flex-1">{b.title}</Text>
          <Button variant="link" size="sm" onPress={() => showSource(-1 - b.pages[0])}><Text>{"s. " + first + (first === last ? "" : "–" + last)}</Text></Button>
        </View>
        {cards.map((p, j) => <NoteCard key={j} s={p} extra summary={summary} listen={summary.audio ? listen : undefined} showSource={showSource} />)}
        {!cards.length && (b.short.length ? <Text variant="caption">Bu parçanın bağlantısı önceki başlıkta yer alıyor.</Text> : <Notice tone="warning">Bu bölüm sayfa görüntüsü üzerinden incelenmeli.</Notice>)}
      </View>
    );
  });
  const other = rows.filter((_, i) => !used.has(i));
  return (
    <View className="gap-4">
      <Text variant="caption">Kısa özet ile yerel modellerin eklediği bilgiler kaynak sırasına göre düzenlendi. Her paragrafın altından asıl metne gidebilirsin.</Text>
      {blocks}
      {other.length > 0 && (
        <View className="gap-2">
          <Text role="heading" aria-level={3} variant="h3">Diğer özet cümleleri</Text>
          {other.map((x, i) => <NoteCard key={i} s={x} summary={summary} listen={summary.audio ? listen : undefined} showSource={showSource} />)}
        </View>
      )}
    </View>
  );
}

function Audit({ summary, open, showSource }: { summary: Summary; open: (block: number) => void; showSource: (src: number) => void }) {
  const report = summary.coverage!;
  const [filter, setFilter] = React.useState<"all" | "detail" | "manual">("all");
  const total = (report.matches.exact || 0) + (report.matches.related || 0) + (report.matches.missing || 0);
  const review = report.refinement;
  return (
    <View className="gap-3">
      <Text variant="caption">Her satır sayfalarda bir başlık veya uzun bir bölümün parçası. Bir kaynağa en az bir bağlantı olması o bölümdeki her iddianın aktarıldığı anlamına gelmez.</Text>
      <View className="flex-row flex-wrap gap-3">
        {(["body", "appendix"] as const).map((k) => report.stats[k]?.total ? (
          <View key={k} className="min-w-40 gap-1 rounded-md bg-surface-3 p-3">
            <Text className="font-semibold">{k === "body" ? "Ana metin" : "Ekler"}</Text>
            <Text>{"Kısa özet · " + report.stats[k].short + "/" + report.stats[k].total}</Text>
            <Text>{"Geniş özet · " + report.stats[k].expanded + "/" + report.stats[k].total}</Text>
          </View>
        ) : null)}
      </View>
      {review?.checked ? (
        <Text>
          {"Yerel modeller geniş özeti kaynakla yeniden karşılaştırdı. " + review.checked + " aday içinden ilk taramada " + review.before + ", son taramada " + review.remaining +
            " aday için yeterli eşleşme bulunamadı. " + review.added + " alıntı eklendi, " + review.clarified + " ifade açıklığa kavuşturuldu." + (review.restored ? " " + review.restored + " kısaltmada bağlam kaybolduğu için özgün cümle gösteriliyor." : "")}
        </Text>
      ) : null}
      <Text>{"Geniş özetteki " + total + " maddeden " + (report.matches.exact || 0) + " tanesi kısa özette aynen geçiyor. " + (report.matches.related || 0) + " cümle için benzer ifade bulundu. " + (report.matches.missing || 0) + " cümlede güvenilir eşleşme yok. Benzerlik doğruluk kanıtı değildir."}</Text>
      <Segments label="Kapsam filtresi" value={filter} options={[["all", "Tümü"], ["detail", "Kısa özette eksik"], ["manual", "Sayfa kontrolü"]] as const} onChange={setFilter} />
      {report.blocks.map((b, i) => {
        const n = (b.points || []).filter((p) => p.match !== "exact").length;
        const manual = !b.short.length && !n;
        if ((filter === "manual" && !manual) || (filter === "detail" && !manual && !n)) return null;
        const first = b.pages[0] + 1;
        const last = b.pages[b.pages.length - 1] + 1;
        return (
          <View key={i} className="flex-row items-center gap-3 border-b border-line py-2">
            <View className="flex-1">
              <Text className="font-semibold">{b.title}</Text>
              <Text variant="caption" className={manual ? "text-on-surface-warning" : ""}>
                {(b.kind === "appendix" ? "Ek · " : "") + "s. " + first + (first === last ? "" : "–" + last) + " · " + (manual ? "Sayfa kontrolü gerekli" : !b.short.length ? "Yalnız geniş özette" : n ? n + " ek kaynak cümlesi" : "Kısa özette bağlantılı")}
              </Text>
            </View>
            <Button variant="secondary" size="sm" onPress={() => (manual ? showSource(-1 - b.pages[0]) : open(i))}><Text>{manual ? "Sayfayı aç" : "İncele"}</Text></Button>
          </View>
        );
      })}
      <Text variant="caption">{"Seçim ve eşleştirme · MiniLM + MS MARCO" + (report.writer ? " · " + report.writer + " · Anlam kontrolü · DeBERTa" : " · Yerel alıntılar")}</Text>
      {report.excluded.length > 0 && <Text variant="caption">{"Dışarıda bırakılan içerik · " + report.excluded.join(" · ")}</Text>}
      <Text variant="caption">Tablolar ve denklemler tek tek doğrulanmaz. Bir sayı uyuşmazlığında kaynakları karşılaştır.</Text>
    </View>
  );
}

/** Sayfa görüntüleri üzerinde okunan kelime ve seçilen kaynak paragrafı. */
function Pages({ book, base, summary, focus, setFocus, time, playing, listen }: {
  book: Book; base: string; summary: Summary | null; focus: { src?: number; page?: number }; setFocus: (f: { src?: number; page?: number }) => void;
  time: number; playing: boolean; listen: (t: number) => void;
}) {
  const words = React.useMemo(() => book.pages.flatMap((p, page) => p.words.filter((w) => Number.isFinite(w.s)).map((w) => ({ ...w, page }))).sort((a, b) => a.s! - b.s!), [book]);
  const [follow, setFollow] = React.useState(store.get("follow", true));
  const [skip, setSkip] = React.useState<Record<string, boolean>>(() => store.get("asides:skip", {}));
  const [width, setWidth] = React.useState(0);
  // Eski oynatıcıdaki görünümler: PDF sayfası, akıcı metin (yeniden satırlanmış) ve yalnız ses.
  const [view, setView] = React.useState<"pdf" | "text" | "audio">(() => store.get("read:view", "pdf"));
  const initial = focus.page ?? (focus.src !== undefined ? summary?.paras[focus.src]?.[0]?.page : undefined);
  const [page, setPage] = React.useState(initial ?? 0);
  React.useEffect(() => {
    if (initial !== undefined) setPage(initial);
  }, [initial]);
  let current: (typeof words)[number] | undefined;
  if (time >= 0) {
    let lo = 0;
    let hi = words.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (words[mid].s! <= time + 0.002) lo = mid + 1;
      else hi = mid;
    }
    current = words[lo - 1];
    if (current && current.e! < time - 0.5) current = undefined;
  }
  React.useEffect(() => {
    if (follow && playing && current && current.page !== page) setPage(current.page);
  }, [follow, playing, current, page]);
  // Atlanacak ek bilgiler (dipnot, şekil yazısı …) oynatılırken geçilir.
  const aside = time >= 0 && playing ? book.asides?.find((a) => skip[a.type] && a.s <= time && time < a.e - 0.05) : undefined;
  React.useEffect(() => {
    if (aside) listen(aside.e);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aside?.s]);
  const p = book.pages[page];
  const scale = width / (p?.width || 1);
  const tint = focus.src !== undefined ? summary?.paras[focus.src]?.filter((x) => x.page === page).flatMap((x) => x.boxes) ?? [] : [];
  const line = current && current.page === page ? p.words.filter((w) => w.line === current!.line && (w.sent === undefined || w.sent === current!.sent)) : [];
  const types = [...new Set((book.asides ?? []).map((a) => a.type))].filter((t) => ASIDES[t]);
  const sectionOptions = (book.sections ?? []).map((x, i) => ({ value: String(i), label: "  ".repeat(Math.max(0, x.level - 1)) + x.title }));
  function tap(x: number, y: number) {
    if (!p || !width) return;
    const fx = x / width;
    const fy = y / (p.height * scale);
    const hit = p.words.filter((w) => Number.isFinite(w.s)).sort((a, b) => Math.hypot((a.x0 + a.x1) / 2 - fx, (a.y0 + a.y1) / 2 - fy) - Math.hypot((b.x0 + b.x1) / 2 - fx, (b.y0 + b.y1) / 2 - fy))[0];
    if (hit && Math.abs((hit.y0 + hit.y1) / 2 - fy) < 0.03) listen(hit.s!);
  }
  return (
    <View className="gap-3">
      <View className="flex-row flex-wrap items-center gap-2">
        <Button variant="secondary" size="icon" aria-label="Önceki sayfa" disabled={page === 0} onPress={() => setPage(page - 1)}><Icon as={ChevronLeft} /></Button>
        <Text>{"Sayfa " + (page + 1) + " / " + book.pages.length}</Text>
        <Button variant="secondary" size="icon" aria-label="Sonraki sayfa" disabled={page >= book.pages.length - 1} onPress={() => setPage(page + 1)}><Icon as={ChevronRight} /></Button>
        {sectionOptions.length > 0 && book.audio && (
          <Picker label="İçindekiler" value="" placeholder="İçindekiler" options={sectionOptions} onChange={(v) => { const sec = book.sections![Number(v)]; setFocus({}); listen(sec.s); }} className="min-w-56" />
        )}
        <View className="flex-row items-center gap-2">
          <Label nativeID="follow">Takip et</Label>
          <Switch aria-labelledby="follow" checked={follow} onCheckedChange={(v) => { setFollow(v); store.set("follow", v); }} />
        </View>
        {focus.src !== undefined && focus.src >= 0 && <Button variant="ghost" size="sm" onPress={() => setFocus({})}><Text>Vurguyu kaldır</Text></Button>}
        {current && current.page !== page && (
          <Button variant="outline" size="sm" onPress={() => setPage(current!.page)}><Icon as={LocateFixed} /><Text>Okunan yere dön</Text></Button>
        )}
      </View>
      <Segments label="Görünüm biçimi" value={view} options={[["pdf", "PDF sayfası"], ["text", "Akıcı metin"], ...(book.audio ? [["audio", "Yalnız ses"] as const] : [])] as const}
        onChange={(v) => { setView(v); store.set("read:view", v); }} />
      {book.audio && <Text variant="caption">Dinlemek için sayfadaki bir satıra dokun. Okunan satır vurgulanır.</Text>}
      {types.length > 0 && book.audio && (
        <Collapsible>
          <CollapsibleTrigger asChild><Button variant="ghost" size="sm" className="self-start"><Icon as={ChevronDown} /><Text>Ek bilgileri atla</Text></Button></CollapsibleTrigger>
          <CollapsibleContent className="gap-2">
            {types.map((t) => (
              <View key={t} className="flex-row items-center justify-between gap-3">
                <Label nativeID={"aside-" + t}>{ASIDES[t]}</Label>
                <Switch aria-labelledby={"aside-" + t} checked={!!skip[t]} onCheckedChange={(v) => { const next = { ...skip, [t]: v }; setSkip(next); store.set("asides:skip", next); }} />
              </View>
            ))}
          </CollapsibleContent>
        </Collapsible>
      )}
      {view === "text" && p && <Flow words={p.words} current={current} listen={listen} />}
      {view === "audio" && <Spoken book={book} words={words} current={current} time={time} />}
      <View onLayout={(e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width)} className={"w-full overflow-hidden rounded-md border border-line" + (view === "pdf" ? "" : " hidden")} style={{ backgroundColor: tokens.page.paper }}>
        {p && width > 0 && view === "pdf" && (
          <Pressable onPress={(e) => {
            // react-native-web dokunma konumunu locationX ile vermez; DOM olayının offsetX/offsetY değeri kullanılır.
            const n = e.nativeEvent as unknown as { locationX?: number; locationY?: number; offsetX?: number; offsetY?: number };
            tap(n.locationX ?? n.offsetX ?? 0, n.locationY ?? n.offsetY ?? 0);
          }} aria-label={"Sayfa " + (page + 1)}>
            <Image source={media(base + p.image)} style={{ width, height: p.height * scale }} resizeMode="contain" accessibilityIgnoresInvertColors />
            {tint.map(([x0, y0, x1, y1], i) => (
              <View key={"t" + i} pointerEvents="none" style={{ position: "absolute", left: x0 * width, top: y0 * p.height * scale, width: (x1 - x0) * width, height: (y1 - y0) * p.height * scale, backgroundColor: tokens.page.tint, borderLeftWidth: 3, borderColor: tokens.page["tint-edge"] }} />
            ))}
            {line.map((w, i) => (
              <View key={"l" + i} pointerEvents="none" style={{ position: "absolute", left: w.x0 * width, top: w.y0 * p.height * scale, width: (w.x1 - w.x0) * width, height: (w.y1 - w.y0) * p.height * scale, backgroundColor: w === current || (w.s === current?.s && w.t === current?.t) ? tokens.page.word : tokens.page.line }} />
            ))}
          </Pressable>
        )}
      </View>
      {current && <Text variant="caption">{"Okunan yer · s. " + (current.page + 1) + " · " + clock(time)}</Text>}
    </View>
  );
}

type PageWord = Book["pages"][number]["words"][number];

/** Akıcı metin: sayfadaki kelimeler cümle cümle yeniden satırlanır; okunan kelime vurgulanır, dokununca oradan dinlenir. */
function Flow({ words, current, listen }: { words: PageWord[]; current?: PageWord & { page: number }; listen: (t: number) => void }) {
  const paragraphs = React.useMemo(() => {
    const out: PageWord[][] = [];
    let last: PageWord | undefined;
    for (const w of words) {
      // Satır arası büyükse veya cümle girintiyle başlıyorsa yeni paragraf.
      if (!last || w.y0 - last.y1 > 0.012 || (w.line !== last.line && w.x0 - last.x0 > 0.03 && w.sent !== last.sent)) out.push([]);
      out[out.length - 1].push(w);
      last = w;
    }
    return out;
  }, [words]);
  return (
    <View className="gap-3 rounded-md border border-line bg-surface-1 p-4">
      {paragraphs.map((para, i) => (
        <Text key={i} className="text-reading text-body-lg">
          {para.map((w, j) => {
            const now = !!current && w.s === current.s && w.t === current.t;
            const line = !!current && w.line === current.line && w.sent === current.sent;
            return (
              <Text key={j} onPress={Number.isFinite(w.s) ? () => listen(w.s!) : undefined}
                className={now ? "rounded-sm bg-brand-subtle font-semibold" : line ? "bg-neutral-subtle" : undefined}>
                {w.t + " "}
              </Text>
            );
          })}
        </Text>
      ))}
    </View>
  );
}

/** Yalnız ses: sayfa yerine okunan cümle ve bölüm büyük yazıyla gösterilir. */
function Spoken({ book, words, current, time }: { book: Book; words: (PageWord & { page: number })[]; current?: PageWord & { page: number }; time: number }) {
  const sentence = current ? words.filter((w) => w.page === current.page && w.sent === current.sent && (current.sent !== undefined || w.line === current.line)) : [];
  const section = [...(book.sections ?? [])].reverse().find((x) => x.s <= time);
  return (
    <View className="min-h-48 justify-center gap-3 rounded-md border border-line bg-surface-1 p-6">
      {section && <Text variant="caption">{section.title}</Text>}
      <Text className="text-reading text-heading-md">
        {sentence.length ? sentence.map((w, i) => <Text key={i} className={w === current || (w.s === current?.s && w.t === current?.t) ? "text-on-surface" : "text-on-surface-subtle"}>{w.t + " "}</Text>) : "Dinlemeyi başlatınca okunan cümle burada görünür."}
      </Text>
      {book.duration ? <Text variant="caption">{clock(time) + " / " + clock(book.duration)}</Text> : null}
    </View>
  );
}

function Practice({ questions, showSource }: { questions: NonNullable<Summary["questions"]>; showSource: (src: number) => void }) {
  const [step, setStep] = React.useState(0);
  const [guess, setGuess] = React.useState("");
  const [state, setState] = React.useState<"ask" | "right" | "wrong" | "shown">("ask");
  const [score, setScore] = React.useState(0);
  const q = questions[step];
  if (!q) {
    return (
      <View className="gap-3">
        <Text variant="h2">Alıştırma tamamlandı</Text>
        <Text>{score + " / " + questions.length + " doğru"}</Text>
        <Button className="self-start" onPress={() => { setStep(0); setScore(0); setState("ask"); setGuess(""); }}><Text>Baştan başla</Text></Button>
      </View>
    );
  }
  const check = () => {
    const ok = fold(guess.trim()) === fold(q.answer);
    setState(ok ? "right" : "wrong");
    if (ok) setScore(score + 1);
  };
  return (
    <View className="gap-3">
      <View className="flex-row items-center gap-2"><Icon as={GraduationCap} /><Text variant="label">{q.title + " · " + (step + 1) + " / " + questions.length}</Text></View>
      <Text className="text-reading text-body-lg">{q.prompt}</Text>
      <Input aria-label="Boşluğa gelen ifade" value={guess} onChangeText={(v) => { setGuess(v); if (state === "wrong") setState("ask"); }} onSubmitEditing={check} autoCapitalize="none" editable={state === "ask" || state === "wrong"} />
      {state === "right" && <Notice>{"Doğru · " + q.answer}</Notice>}
      {state === "wrong" && <Notice tone="warning">Bu ifade değil. Tekrar dene veya yanıtı göster.</Notice>}
      {state === "shown" && <Notice>{"Yanıt · " + q.answer}</Notice>}
      <View className="flex-row flex-wrap gap-2">
        {(state === "ask" || state === "wrong") && <Button onPress={check} disabled={!guess.trim()}><Text>Kontrol et</Text></Button>}
        {(state === "ask" || state === "wrong") && <Button variant="secondary" onPress={() => setState("shown")}><Text>Yanıtı göster</Text></Button>}
        {(state === "right" || state === "shown") && <Button onPress={() => { setStep(step + 1); setState("ask"); setGuess(""); }}><Text>{step === questions.length - 1 ? "Bitir" : "Sonraki soru"}</Text></Button>}
        <Button variant="link" onPress={() => showSource(q.src)}><Text>Kaynağı göster</Text></Button>
      </View>
    </View>
  );
}
