// Cümle eşlemeli dinleme (reader/player/listen.html). Okunan cümle ve kelime vurgulanır, dinleme biçimleri
// (kesintisiz, hatırlama molası, cümlede dur, cümleyi tekrarla, pasajda dur), yer imleri ve kaynak paragrafı.
import {
  Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
  Icon, Input, Label, Slider, Spinner, Switch, Text,
} from "@kit/ui-native";
import { onPlayback, reportPlayer } from "../src/remote";
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, type AudioPlayer } from "expo-audio";
import { router, useLocalSearchParams } from "expo-router";
import { Bookmark, ChevronLeft, ChevronRight, ListTree, Pause, Play, Settings2, SkipBack, SkipForward, Sparkles } from "lucide-react-native";
import * as React from "react";
import { FlatList, Platform, Pressable, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import type { Library } from "../src/actions";
import { clock, locate, number } from "../src/format";
import { flatten, missing, sameTitle, type Extra, type Group, type Plan, type Row } from "../src/record";
import { getJson, media, useJson } from "../src/server";
import * as store from "../src/store";
import { AppBar, Notice, openExternal, Picker, Segments, Sheet, Wrap } from "../src/ui";

type Mode = "flow" | "recall" | "pause" | "loop" | "section";
const MODES: { value: Mode; label: string }[] = [
  { value: "flow", label: "Kesintisiz" }, { value: "recall", label: "Hatırlama molası" }, { value: "pause", label: "Cümlede dur" },
  { value: "loop", label: "Cümleyi tekrarla" }, { value: "section", label: "Pasajda dur" },
];
const SPEEDS = [0.65, 0.75, 0.85, 0.9, 1, 1.1, 1.2, 1.25, 1.4, 1.5, 1.75, 2].map((n) => ({ value: String(n), label: n + "×" }));
const setting = <T,>(key: string, fallback: T) => store.get<T>("listen:" + key, fallback);
const bool = (v: unknown) => v === true || v === "true";

type Display =
  | { kind: "chapter"; key: string; group: Group; row: number }
  | { kind: "group"; key: string; group: Group; row: number; label: boolean }
  | { kind: "line"; key: string; row: number }
  | { kind: "notes"; key: string; group: Group; groupIndex: number };

function layout(plan: Plan, rows: Row[]): Display[] {
  const out: Display[] = [];
  let i = 0;
  plan.groups.forEach((group, groupIndex) => {
    const start = i;
    if (group.chapter && group.index === 0) out.push({ kind: "chapter", key: "c" + groupIndex, group, row: start });
    if (!(sameTitle(group) && group.index === 0)) out.push({ kind: "group", key: "g" + groupIndex, group, row: start, label: !sameTitle(group) });
    const last = group === plan.groups.at(-1) || (!!group.chapter && plan.groups[groupIndex + 1]?.chapter?.id !== group.chapter.id);
    const notes = group.reading ?? plan.reading?.filter((n) => n.group === groupIndex);
    if (last && notes?.length) out.push({ kind: "notes", key: "n" + groupIndex, group, groupIndex });
    for (const _ of group.items) out.push({ kind: "line", key: "l" + i, row: i++ });
    if (!last && notes?.length) out.push({ kind: "notes", key: "n" + groupIndex, group, groupIndex });
  });
  void rows;
  return out;
}

const Line = React.memo(function Line({ row, active, word, marked, size, words, onPlay, onSource }: {
  row: Row; active: boolean; word: number; marked: boolean; size: number; words: boolean; onPlay: (i: number) => void; onSource: (i: number) => void;
}) {
  const page = row.citePage;
  const label = row.delivery ? "Okunuş · " : row.wording ? (row.readingKind === "comparison" ? "Karşılaştırma · " : row.readingKind === "restored" ? "Düzeltme · " : "Açıklama · ") : "";
  return (
    <View className={"flex-row items-start gap-2 rounded-md px-2 py-1 " + (active ? "bg-selected" : "") + (marked ? " border-l-4 border-line-brand" : "")}>
      <Pressable className="flex-1" onPress={() => onPlay(row.index)} aria-label="Bu cümleden dinle" role="button">
        <Text style={{ fontSize: size, lineHeight: size * 1.5 }} className={"text-reading " + (row.wording ? "text-on-surface-subtle" : "")}>
          {active && words
            ? row.shown.split(/\s+/).map((w, i) => (
                <Text key={i} style={{ fontSize: size, lineHeight: size * 1.5 }} className={"text-reading " + (i === word ? "rounded-sm bg-brand-subtle text-on-surface" : "")}>
                  {(i ? " " : "") + w}
                </Text>
              ))
            : row.shown}
        </Text>
      </Pressable>
      <Button variant="ghost" size="xs" onPress={() => onSource(row.index)} aria-label={"Kaynak paragrafı · " + label + "s. " + page}>
        <Text>{label + "s. " + page}</Text>
      </Button>
    </View>
  );
});

function Player({ plan, lib, autoplay, at, edition }: { plan: Plan; lib?: Library; autoplay: boolean; at: number | null; edition: string }) {
  const inset = useSafeAreaInsets();
  const rows = React.useMemo(() => flatten(plan).map((r) => ({ ...r, citePage: (plan.contexts[String(r.src)]?.parts[0]?.page ?? 0) + 1 })), [plan]);
  const items = React.useMemo(() => layout(plan, rows), [plan, rows]);
  const indexOfRow = React.useMemo(() => {
    const map: number[] = [];
    items.forEach((d, i) => d.kind === "line" && (map[d.row] = i));
    return map;
  }, [items]);
  const key = "pos:" + plan.fingerprint;
  const player = useAudioPlayer(media(plan.base + plan.audio), { updateInterval: 100 });
  const status = useAudioPlayerStatus(player);
  const [mode, setMode] = React.useState<Mode>(setting("mode", "flow"));
  const [follow, setFollow] = React.useState(bool(setting("follow", true)));
  const [words, setWords] = React.useState(bool(setting("words", true)));
  const [smart, setSmart] = React.useState(bool(setting("smart", false)));
  const [continuous, setContinuous] = React.useState(bool(setting("continuous", false)));
  const [muted, setMuted] = React.useState(false);
  const [font, setFont] = React.useState(Number(setting("font", "22")) || 22);
  const [speed, setSpeed] = React.useState(String(setting("speed", "1")));
  const [marks, setMarks] = React.useState(() => new Set(setting<number[]>("marks:" + plan.fingerprint, []).filter((i) => rows[i])));
  const [outline, showOutline] = React.useState(false);
  const [options, showOptions] = React.useState(false);
  const [source, showSource] = React.useState<Row>();
  const [recall, setRecall] = React.useState<{ last: number; answer: boolean }>();
  const [extras, setExtras] = React.useState<{ list: Extra[]; full: string | null; paras: { page: number }[][] }>();
  const [evidence, showEvidence] = React.useState(false);
  const [finished, setFinished] = React.useState(false);
  const [error, setError] = React.useState("");
  const list = React.useRef<FlatList<Display>>(null);
  const stopAt = React.useRef<{ end: number; resume: number; loop: boolean; recall: boolean } | null>(null);
  const touched = React.useRef(false);
  const pausedAt = React.useRef(0);
  const lastWrite = React.useRef(0);
  const started = React.useRef(false);
  const t = status.currentTime;
  const active = rows.length ? locate(rows, t) : -1;
  const item = rows[active];

  const docs = React.useMemo(() => (lib ? lib.rows.filter((r) => lib.listening[r.id]) : []), [lib]);
  const next = plan.kind === "collection" ? undefined : docs[docs.findIndex((d) => d.id === plan.id) + 1];

  const persist = React.useCallback(() => {
    if (!touched.current || !status.isLoaded) return;
    store.set("listen:" + key, status.didJustFinish ? 0 : player.currentTime);
    store.set("listen:time:" + key, !player.playing && pausedAt.current ? pausedAt.current : Date.now());
  }, [key, player, status.isLoaded, status.didJustFinish]);

  React.useEffect(() => {
    setAudioModeAsync({ playsInSilentMode: true, shouldPlayInBackground: true }).catch(() => {});
  }, []);
  React.useEffect(() => {
    player.setPlaybackRate(Number(speed) || 1, "high");
    player.shouldCorrectPitch = true;
  }, [player, speed, status.isLoaded]);
  React.useEffect(() => {
    player.muted = muted;
  }, [player, muted]);

  // Konumu geri yükle, gerekirse oynatmaya başla.
  React.useEffect(() => {
    if (!status.isLoaded || started.current) return;
    started.current = true;
    restorePrevious(plan, rows);
    const resume = Math.min(at ?? store.get("listen:" + key, 0), plan.duration - 0.1);
    if (resume > 0) {
      player.seekTo(resume);
      pausedAt.current = store.get("listen:time:" + key, 0);
    }
    if (at !== null) touched.current = true;
    if (autoplay) {
      touched.current = true;
      player.play();
    }
    setTimeout(() => scrollTo(locate(rows, resume), false), 200);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status.isLoaded]);

  // Kayıt dışındaki alıntılar (kısa özet JSON'u ile karşılaştırma).
  React.useEffect(() => {
    const row = lib?.rows.find((r) => r.id === plan.id);
    if (!row?.summaryAudio) return;
    getJson<Parameters<typeof missing>[1]>("/output/" + row.summaryAudio.replace(/\.m4a$/, ".json"))
      .then((notes) => setExtras({ list: missing(plan, notes), full: row.audio ? "/output/" + row.audio : null, paras: notes.paras }))
      .catch(() => setExtras(undefined));
  }, [lib, plan]);

  function scrollTo(row: number, animated = true) {
    const index = indexOfRow[row];
    if (index === undefined) return;
    list.current?.scrollToIndex({ index, viewPosition: 0.4, animated });
  }
  function arm(at = player.currentTime) {
    stopAt.current = null;
    if (!rows.length || mode === "flow") return;
    const current = locate(rows, at);
    let last = current;
    if (mode === "section" || mode === "recall") while (last + 1 < rows.length && rows[last + 1].groupIndex === rows[current].groupIndex) last++;
    stopAt.current = { end: rows[last].e, resume: mode === "loop" ? current : last + 1, loop: mode === "loop", recall: mode === "recall" };
  }
  function seek(time: number, restore = false) {
    if (!restore) touched.current = true;
    setFinished(false);
    pausedAt.current = 0;
    const target = Math.min(plan.duration, Math.max(0, time));
    player.seekTo(target);
    arm(target);
  }
  function play() {
    if (recall) return;
    if (status.didJustFinish || player.currentTime >= plan.duration - 0.01) seek(0);
    arm();
    touched.current = true;
    player.play();
  }
  function toggle() {
    if (player.playing) {
      player.pause();
      pausedAt.current = Date.now();
      persist();
      return;
    }
    const n = locate(rows, player.currentTime);
    if (smart && pausedAt.current && Date.now() - pausedAt.current >= 30000 && player.currentTime < rows[n].e) seek(rows[n].s);
    play();
  }
  // Dış uygulamadan (MCP) gelen oynatma komutları; oynatıcı durumu geri bildirilir.
  const remote = React.useRef({ play, toggle, seek });
  remote.current = { play, toggle, seek };
  React.useEffect(() => onPlayback((c) => {
    if (c.action === "play" && !player.playing) remote.current.play();
    else if (c.action === "pause" && player.playing) remote.current.toggle();
    else if (c.action === "toggle") remote.current.toggle();
    else if (c.action === "seek" && c.t !== undefined) remote.current.seek(c.t);
    else if (c.action === "rate" && c.rate) setSpeed(String(c.rate));
  }), [player]);
  React.useEffect(() => {
    reportPlayer({ id: plan.id, title: plan.title, playing: status.playing, t: Math.round(status.currentTime), duration: Math.round(plan.duration) });
  }, [plan.id, plan.title, plan.duration, status.playing, Math.round(status.currentTime / 10)]);
  React.useEffect(() => () => reportPlayer({}), []);
  const jump = React.useCallback((index: number, start = true) => {
    const i = Math.max(0, Math.min(index, rows.length - 1));
    seek(rows[i].s);
    if (start) play();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, mode, recall]);
  function bookmark() {
    if (active < 0) return;
    const nextMarks = new Set(marks);
    if (nextMarks.has(active)) nextMarks.delete(active);
    else nextMarks.add(active);
    setMarks(nextMarks);
    store.set("listen:marks:" + plan.fingerprint, [...nextMarks]);
  }

  // Zaman güncellemeleri: durma noktaları, kayıt, takip.
  const lastActive = React.useRef(-1);
  React.useEffect(() => {
    if (!status.isLoaded) return;
    const stop = stopAt.current;
    if (stop && status.playing && t >= stop.end) {
      stopAt.current = null;
      if (stop.recall) {
        player.pause();
        if (stop.resume < rows.length) seek(rows[stop.resume].s);
        persist();
        setRecall({ last: stop.resume - 1, answer: false });
      } else if (stop.loop) jump(stop.resume, false);
      else if (stop.resume < rows.length) {
        player.pause();
        seek(rows[stop.resume].s);
        persist();
      }
    }
    if (Date.now() - lastWrite.current > 2000 && status.playing) {
      persist();
      lastWrite.current = Date.now();
    }
    if (active !== lastActive.current) {
      lastActive.current = active;
      if (follow && status.playing && !source) scrollTo(active);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, status.playing]);

  React.useEffect(() => {
    if (!status.didJustFinish) return;
    persist();
    if (mode === "recall") {
      stopAt.current = null;
      setRecall({ last: rows.length - 1, answer: false });
      return;
    }
    if (mode === "loop") return jump(active);
    if (next && continuous && mode === "flow") {
      router.replace({ pathname: "/listen", params: { id: next.id, play: "1" } });
      return;
    }
    setFinished(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status.didJustFinish]);

  React.useEffect(() => () => persist(), [persist]);
  React.useEffect(() => {
    if (Platform.OS !== "web") return;
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.altKey || e.ctrlKey || e.metaKey || target.matches("input,select,textarea") || document.querySelector("[role=dialog]")) return; // kit-allow: DOM seçicisi, sınıf değil
      const action = ({ " ": toggle, ArrowLeft: () => jump(active - 1), ArrowRight: () => jump(active + 1), b: bookmark, r: () => jump(active) } as Record<string, () => void>)[e.key];
      if (action) {
        e.preventDefault();
        action();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  React.useEffect(() => {
    if (status.isLoaded) return;
    const timer = setTimeout(() => !player.isLoaded && setError("Ses dosyası yüklenemedi. Bağlantını kontrol edip sayfayı yenile."), 20000);
    return () => clearTimeout(timer);
  }, [status.isLoaded, player]);

  const word = React.useMemo(() => {
    if (!item || !words || t < item.s || t >= item.e) return -1;
    let w = -1;
    item.times.forEach((v, i) => v !== null && v <= t && (w = i));
    return w;
  }, [item, t, words]);

  const chapter = item?.group.chapter;
  const studio = item && {
    pathname: "/studio" as const,
    params: { id: chapter?.id ?? plan.id, edition: plan.kind === "collection" || edition === "topics" ? "topics" : edition === "deep" ? "deep" : "listen", t: String(Math.max(0, item.s - (chapter?.content ?? 0))) },
  };
  const readId = chapter?.id ?? (plan.kind === "collection" ? plan.chapters?.[0].id : plan.id) ?? plan.id;
  const where = item ? (chapter ? chapter.label : active + 1 + " / " + rows.length) + (sameTitle(item.group) ? "" : " · " + item.group.label) : "";
  const editions = lib && plan.kind !== "collection"
    ? ([["topics", "Kapsamlı özet", lib.topics[plan.id]], ["listen", "Akıcı dinle", lib.listening[plan.id]], ["deep", "Derin dinle", lib.deep[plan.id]?.extra ? lib.deep[plan.id] : undefined]] as const).filter(([, , e]) => e)
    : [];
  const total = (plan as { words?: number }).words ?? (plan.audit as { words?: number } | undefined)?.words;
  const meta = (plan.kind === "collection" ? "Kitap özeti" : plan.kind === "paper" ? "Makale" : "Kitap bölümü") + " · " + clock(plan.duration) + " · " +
    (plan.kind === "collection" ? plan.chapters?.length + " bölüm" : plan.groups.length + " pasaj") + (total ? " · " + number(total) + " kelime" : "");

  const outlineContent = (
    <View className="gap-3">
      {marks.size > 0 && (
        <View className="gap-1">
          <Text variant="label">İşaretlediklerim</Text>
          {[...marks].sort((a, b) => a - b).map((i) => (
            <Button key={i} variant="ghost" className="justify-between" onPress={() => { showOutline(false); jump(i); }}>
              <Text numberOfLines={1} className="flex-1">{rows[i].shown.split(" ").slice(0, 5).join(" ")}…</Text>
              <Text variant="caption">{clock(rows[i].s)}</Text>
            </Button>
          ))}
        </View>
      )}
      <Text variant="label">{plan.kind === "collection" ? "Kitabın bölümleri" : "Pasajlar"}</Text>
      {plan.kind === "collection"
        ? plan.chapters!.map((c) => (
            <Button key={c.id} variant={chapter?.id === c.id ? "secondary" : "ghost"} aria-current={chapter?.id === c.id || undefined} className="justify-between" onPress={() => { showOutline(false); seek(c.start); scrollTo(locate(rows, c.start)); }}>
              <Text numberOfLines={1} className="flex-1">{c.label}</Text>
              <Text variant="caption">{clock(c.start)}</Text>
            </Button>
          ))
        : plan.groups.map((g, gi) => {
            const first = rows.findIndex((r) => r.groupIndex === gi);
            return (
              <Button key={gi} variant={item?.groupIndex === gi ? "secondary" : "ghost"} aria-current={item?.groupIndex === gi || undefined} className="justify-between" onPress={() => { showOutline(false); jump(first); }}>
                <Text numberOfLines={1} className="flex-1">{g.label}</Text>
                <Text variant="caption">{clock(g.s)}</Text>
              </Button>
            );
          })}
      <View className="gap-1 border-t border-line pt-3">
        {plan.kind !== "collection" && lib?.whole?.chapters.some((c) => c.id === plan.id) && (
          <Button variant="link" className="self-start" onPress={() => router.push({ pathname: "/listen", params: { id: "whole", chapter: plan.id } })}><Text>Kitabın tüm özetini aç</Text></Button>
        )}
        {extras && extras.list.length > 0 && (
          <Button variant="link" className="self-start" onPress={() => { showOutline(false); player.pause(); showEvidence(true); }}><Text>Kayıt dışındaki alıntılar · {extras.list.length}</Text></Button>
        )}
        <Button variant="link" className="self-start" onPress={() => router.push({ pathname: "/read", params: { id: readId, notes: "detail" } })}><Text>Geniş özeti oku</Text></Button>
        <Button variant="link" className="self-start" onPress={() => router.push({ pathname: "/read", params: { id: readId, full: "1" } })}><Text>Tam metne geç</Text></Button>
        <Button variant="link" className="self-start" onPress={() => openExternal(plan.base + plan.audio, plan.id + (plan.kind === "collection" || edition === "topics" ? "-kapsamli-ozet" : edition === "deep" ? "-derin" : "-pasajlar") + ".m4a")}><Text>Ses dosyasını indir</Text></Button>
      </View>
      <Audit plan={plan} />
    </View>
  );

  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/" title={plan.title}>
        {studio && (
          <Button variant="ghost" size="sm" aria-label="Şekil ve video üret" onPress={() => router.push(studio)}>
            <Icon as={Sparkles} /><Text className="hidden sm:flex">Üret</Text>
          </Button>
        )}
        <Button variant="ghost" size="sm" aria-label="İçerik" onPress={() => showOutline(true)}>
          <Icon as={ListTree} /><Text className="hidden sm:flex">İçerik</Text>
        </Button>
        <Button variant="ghost" size="icon" aria-label="Okuma ve dinleme ayarları" onPress={() => showOptions(true)}>
          <Icon as={Settings2} />
        </Button>
      </AppBar>
      <FlatList
        ref={list}
        data={items}
        keyExtractor={(d) => d.key}
        extraData={[active, word, marks, font, words]}
        initialNumToRender={40}
        windowSize={15}
        onScrollToIndexFailed={({ index, averageItemLength }) => {
          list.current?.scrollToOffset({ offset: index * averageItemLength, animated: false });
          setTimeout(() => list.current?.scrollToIndex({ index, viewPosition: 0.4, animated: false }), 120);
        }}
        ListHeaderComponent={
          <Wrap className="gap-3 pb-2 pt-4">
            {editions.length > 1 && (
              <Segments
                label="Dinleme sürümü"
                value={edition}
                options={editions.map(([e, label, track]) => [e, label + " · " + clock(track!.duration)] as const)}
                onChange={(e) => router.replace({ pathname: "/listen", params: { id: plan.id, ...(e === "listen" ? {} : { edition: e }) } })}
              />
            )}
            <Text variant="caption">{meta}</Text>
            <Text role="heading" aria-level={1} variant="h1">{plan.title}</Text>
            {plan.kind === "collection" && plan.chapters && (
              <View className="flex-row flex-wrap items-center gap-2">
                <Picker label="Bölüme git" value={chapter?.id ?? ""} options={plan.chapters.map((c) => ({ value: c.id, label: c.label }))} onChange={(id) => { const c = plan.chapters!.find((x) => x.id === id)!; seek(c.start); persist(); scrollTo(locate(rows, c.start)); }} className="min-w-56" />
                <Button variant="secondary" onPress={() => { seek(plan.chapters![0].start); play(); }}><Text>En baştan</Text></Button>
              </View>
            )}
            <Text variant="caption">Dinlemek için cümleye, kaynağı görmek için sayfa numarasına dokun.</Text>
            {error ? <Notice tone="negative">{error}</Notice> : null}
          </Wrap>
        }
        renderItem={({ item: d }) => {
          if (d.kind === "chapter") {
            const c = d.group.chapter!;
            return (
              <Wrap className="gap-1 pb-1 pt-6">
                <Text variant="caption">{clock(c.start) + " · " + number(c.words) + " kelime"}</Text>
                <View className="flex-row flex-wrap items-center justify-between gap-2">
                  <Text role="heading" aria-level={2} variant="h2" className="flex-1">{c.label}</Text>
                  {sameTitle(d.group) && <Button variant="secondary" size="sm" onPress={() => { seek(c.start); play(); }}><Text>Buradan dinle</Text></Button>}
                </View>
              </Wrap>
            );
          }
          if (d.kind === "group")
            return (
              <Wrap className={"flex-row flex-wrap items-center justify-between gap-2 pb-1 pt-4 " + (d.group.extra ? "opacity-90" : "")}>
                <View className="flex-1">
                  {d.label && <Text role="heading" aria-level={3} variant="h3">{d.group.label}</Text>}
                  {d.group.extra && <Text variant="caption">{d.group.items[0].section}</Text>}
                </View>
                <Button variant="ghost" size="sm" onPress={() => jump(d.row)}><Text>Buradan dinle</Text></Button>
              </Wrap>
            );
          if (d.kind === "notes") {
            const notes = d.group.reading ?? plan.reading?.filter((n) => n.group === d.groupIndex) ?? [];
            return (
              <Wrap className="py-2">
                <View className="gap-2 rounded-md bg-surface-3 p-3">
                  <Text variant="caption">Ek okuma notları · Ses kaydına dahil değil</Text>
                  {notes.map((n, i) => (
                    <View key={i} className="gap-1">
                      <Text className="text-reading">{n.kind === "conflict" ? <Text className="font-semibold">Kaynakta farklı sonuçlar var. </Text> : null}{n.text}</Text>
                      <View className="flex-row flex-wrap gap-1">
                        {[...new Map(n.src.map((src, j) => [n.pages[j], src])).entries()].map(([page, src]) => (
                          <Button key={page} variant="link" size="xs" onPress={() => router.push({ pathname: "/read", params: { id: d.group.chapter?.id ?? plan.id, full: "1", src: String(src) } })}><Text>s. {page}</Text></Button>
                        ))}
                      </View>
                    </View>
                  ))}
                </View>
              </Wrap>
            );
          }
          return (
            <Wrap>
              <Line row={rows[d.row]} active={d.row === active} word={d.row === active ? word : -1} marked={marks.has(d.row)} size={font} words={words} onPlay={jump} onSource={(i) => { player.pause(); showSource(rows[i]); }} />
            </Wrap>
          );
        }}
        ListFooterComponent={
          <Wrap className="gap-3 py-6">
            {finished && (
              <View className="gap-2 rounded-md bg-surface-3 p-inset-card">
                <Text role="status" className="text-heading-sm">
                  {plan.kind === "collection" ? "Kitap özeti tamamlandı · " + plan.chapters?.length + " bölüm" : plan.audit ? "Bölüm özeti tamamlandı" : plan.summarySentences ? "Kısa özetin sonu · " + plan.summarySentences + " cümle" : "Kaydın sonu"}
                </Text>
                <View className="flex-row flex-wrap gap-2">
                  <Button onPress={() => { seek(0); play(); }}><Text>Baştan dinle</Text></Button>
                  <Button variant="secondary" onPress={() => router.push({ pathname: "/read", params: { id: readId, notes: "detail" } })}><Text>Geniş özeti oku</Text></Button>
                </View>
              </View>
            )}
            {next && (
              <Button variant="link" className="self-start" onPress={() => router.replace({ pathname: "/listen", params: { id: next.id } })}><Text>Sıradaki · {next.title}</Text><Icon as={ChevronRight} /></Button>
            )}
            {(plan as { extras?: { id: string; label: string }[] }).extras?.length ? (
              <View className="gap-1">
                <Text variant="h3">Ekler</Text>
                {(plan as { extras?: { id: string; label: string }[] }).extras!.map((x) => (
                  <Button key={x.id} variant="link" className="self-start" onPress={() => router.push({ pathname: "/listen", params: { id: x.id, edition: "topics" } })}><Text>{x.label}</Text></Button>
                ))}
              </View>
            ) : null}
            {Platform.OS === "web" && <Text variant="caption">Boşluk ile oynat veya durdur. ← ve → ile cümle değiştir. B ile işaretle, R ile tekrarla.</Text>}
          </Wrap>
        }
      />
      <View role="region" aria-label="Oynatma" className="border-t border-line bg-surface-1 px-4 pt-2" style={{ paddingBottom: inset.bottom + 8 }}>
        <View className="mx-auto w-full max-w-5xl gap-1">
          <View className="flex-row items-center gap-3">
            <Text variant="caption" className="w-14">{clock(t)}</Text>
            <Slider className="flex-1" aria-label="Ses konumu" min={0} max={plan.duration || 1} step={0.5} value={[t]} onValueCommit={([v]) => { seek(v); persist(); }} />
            <Text variant="caption" className="w-14 text-right">{clock(plan.duration)}</Text>
          </View>
          <View className="flex-row items-center justify-between gap-2">
            <View className="flex-row items-center gap-1">
              <Button variant="ghost" size="icon" aria-label="Önceki cümle" disabled={active <= 0} onPress={() => jump(active - 1)}><Icon as={SkipBack} /></Button>
              <Button size="icon-lg" aria-label={status.playing ? "Duraklat" : "Oynat"} onPress={toggle} disabled={!status.isLoaded}>
                {status.isLoaded ? <Icon as={status.playing ? Pause : Play} /> : <Spinner />}
              </Button>
              <Button variant="ghost" size="icon" aria-label="Sonraki cümle" disabled={active >= rows.length - 1} onPress={() => jump(active + 1)}><Icon as={SkipForward} /></Button>
            </View>
            <Pressable className="flex-1" aria-label="Okunan cümleye dön" role="button" onPress={() => scrollTo(active)}>
              <Text numberOfLines={1} className="text-center text-on-surface-subtle">{finished ? "Kaydın sonu" : where}</Text>
            </Pressable>
            <View className="flex-row items-center gap-1">
              <Button variant="ghost" size="icon" aria-label="Cümleyi işaretle" aria-pressed={marks.has(active)} onPress={bookmark}>
                <Icon as={Bookmark} fill={marks.has(active) ? "currentColor" : "none"} />
              </Button>
              <Picker label="Oynatma hızı" value={speed} options={SPEEDS} onChange={(v) => { setSpeed(v); store.set("listen:speed", v); }} className="w-24" />
            </View>
          </View>
        </View>
      </View>

      <Sheet open={outline} onClose={() => showOutline(false)} title="İçerik" side={Platform.OS === "web" ? "right" : "bottom"}>{outlineContent}</Sheet>
      <Sheet open={options} onClose={() => showOptions(false)} title="Ayarlar">
        <View className="gap-1">
          <Label>Dinleme biçimi</Label>
          <Picker label="Dinleme biçimi" value={mode} options={MODES} onChange={(v) => { setMode(v as Mode); store.set("listen:mode", v); stopAt.current = null; }} />
        </View>
        {([
          ["follow", "Okunan cümleyi takip et", follow, setFollow],
          ["words", "Kelimeyi vurgula", words, setWords],
          ["smart", "30 saniyelik aradan sonra cümle başına dön", smart, setSmart],
          ["continuous", "Sıradaki kayda geç", continuous, setContinuous],
        ] as const).map(([k, label, value, set]) => (
          <View key={k} className="flex-row items-center justify-between gap-3">
            <Label nativeID={"opt-" + k} className="flex-1">{label}</Label>
            <Switch aria-labelledby={"opt-" + k} checked={value} onCheckedChange={(v) => { set(v); store.set("listen:" + k, v); }} />
          </View>
        ))}
        <View className="flex-row items-center justify-between gap-3">
          <Label nativeID="opt-muted" className="flex-1">Sesi kapat</Label>
          <Switch aria-labelledby="opt-muted" checked={muted} onCheckedChange={setMuted} />
        </View>
        <View className="gap-2">
          <Label>Yazı boyutu · {font}</Label>
          <Slider aria-label="Yazı boyutu" min={17} max={32} step={1} value={[font]} onValueChange={([v]) => setFont(v)} onValueCommit={([v]) => store.set("listen:font", String(v))} />
        </View>
      </Sheet>

      <Dialog open={!!source} onOpenChange={(v) => !v && showSource(undefined)}>
        {source && <SourceDialog row={source} plan={plan} close={() => showSource(undefined)} />}
      </Dialog>
      <Dialog open={!!recall} onOpenChange={(v) => !v && setRecall(undefined)}>
        {recall && (
          <RecallDialog
            plan={plan} rows={rows} last={recall.last} answer={recall.answer} reveal={() => setRecall({ ...recall, answer: true })}
            again={() => { const first = recall.last + 1 - rows[recall.last].group.items.length; setRecall(undefined); jump(first); }}
            resume={() => { const final = recall.last === rows.length - 1; setRecall(undefined); if (final) { jump(0, false); persist(); scrollTo(0); } else jump(recall.last + 1); }}
            close={() => setRecall(undefined)}
          />
        )}
      </Dialog>
      {extras && <Evidence open={evidence} close={() => showEvidence(false)} extras={extras} readId={plan.id} />}
    </View>
  );
}

function restorePrevious(plan: Plan, rows: Row[]) {
  const prev = plan.previous as { fingerprint: string; items?: [number, number][] } | undefined;
  if (!prev || prev.fingerprint === plan.fingerprint || !prev.items) return;
  const key = "listen:marks:" + plan.fingerprint;
  if (store.get(key, null) === null) {
    const moved = store.get<number[]>("listen:marks:" + prev.fingerprint, []).map((i) => prev.items![i]?.[1]).filter((i) => rows[i]);
    if (moved.length) store.set(key, [...new Set(moved)]);
  }
  if (store.get("listen:pos:" + plan.fingerprint, null) !== null) return;
  const old = store.get("listen:pos:" + prev.fingerprint, 0);
  if (old > 0) {
    const idx = prev.items.filter(([s]) => s <= old).at(-1)?.[1];
    if (idx !== undefined && rows[idx]) store.set("listen:pos:" + plan.fingerprint, rows[idx].s);
  }
}

function SourceDialog({ row, plan, close }: { row: Row; plan: Plan; close: () => void }) {
  const p = plan.contexts[String(row.src)];
  const quote = row.quote ?? row.text;
  const id = row.group?.chapter?.id || plan.id;
  const open = (src: number) => { close(); router.push({ pathname: "/read", params: { id, full: "1", src: String(src) } }); };
  const flagged = row.qc && (row.qc.flags.length || row.qc.sequence_error > 0.12);
  return (
    <DialogContent className="max-w-2xl">
      <DialogHeader>
        <DialogTitle>{row.section + " · s. " + ((p?.parts[0]?.page ?? 0) + 1)}</DialogTitle>
      </DialogHeader>
      <ScrollView className="max-h-96">
        <Text className="text-reading">
          {p?.text.slice(0, row.offset)}
          <Text className="rounded-sm bg-brand-subtle text-reading">{quote}</Text>
          {p?.text.slice(row.offset + quote.length)}
        </Text>
      </ScrollView>
      {row.wording && (
        <Text variant="caption">
          {row.readingKind === "comparison" ? "Kaynakta farklı sonuçlar bildirildi. Ses kaydı bunları karşılaştırıyor." : row.readingKind === "restored" ? "PDF’de bozulmuş sözcükler kitabın başka yerlerindeki yazımla karşılaştırılarak düzeltildi." : "Ses kaydında yerel modelin doğrulanan açıklaması kullanıldı. İşaretli metin özgün alıntıdır."}
        </Text>
      )}
      {flagged ? <Notice tone="warning">Bu cümlede ses tanıma ile metin arasında fark bulundu. Özellikle adları, sayıları ve birimleri kaynaktan kontrol edebilirsin.</Notice> : null}
      {row.delivery && (
        <View className="gap-1">
          <Text variant="label">{row.delivery.support ? "Kaynakla karşılaştırılan okunuş" : "Seslendirmede kullanılan okunuş"}</Text>
          <Text>{row.spoken}</Text>
          {(row.delivery.support?.refs || []).map((src) => <Button key={src} variant="link" className="self-start" onPress={() => open(src)}><Text>Dayanak paragrafı {src + 1}</Text></Button>)}
        </View>
      )}
      {row.wording && (row.refs || []).filter((src) => src !== (row.original ?? row.src)).map((src) => <Button key={src} variant="link" className="self-start" onPress={() => open(src)}><Text>İlgili paragraf {src + 1}</Text></Button>)}
      <DialogFooter>
        <Button variant="secondary" onPress={() => open(Number(row.original ?? row.src))}><Text>Sayfada göster</Text></Button>
        <Button onPress={close}><Text>Kapat</Text></Button>
      </DialogFooter>
    </DialogContent>
  );
}

function RecallDialog({ plan, rows, last, answer, reveal, again, resume, close }: {
  plan: Plan; rows: Row[]; last: number; answer: boolean; reveal: () => void; again: () => void; resume: () => void; close: () => void;
}) {
  const group = rows[last].group;
  const number = plan.groups.indexOf(group);
  const prompt = plan.recall?.[number];
  const sentence = group.items[prompt?.[0] ?? 0];
  const chars = Array.from(sentence.wording ?? sentence.text);
  const valid = !!prompt && prompt[1] >= 0 && prompt[2] > prompt[1] && prompt[2] <= chars.length;
  const final = last === rows.length - 1;
  return (
    <DialogContent className="max-w-xl">
      <DialogHeader>
        <DialogTitle>{group.label + " · " + (number + 1) + " / " + plan.groups.length}</DialogTitle>
      </DialogHeader>
      <Text variant="label">{answer ? "Dinlediğin metin" : valid ? "Boşluğa ne geliyor?" : "Bu pasajın ana fikrini hatırla."}</Text>
      <Text aria-live="polite" className="text-reading text-body-lg">
        {valid ? (
          <>
            {chars.slice(0, prompt![1]).join("")}
            <Text className="rounded-sm bg-brand-subtle text-reading text-body-lg">{answer ? chars.slice(prompt![1], prompt![2]).join("") : "_____"}</Text>
            {chars.slice(prompt![2]).join("")}
          </>
        ) : answer ? group.items.map((s) => s.wording ?? s.text).join(" ") : ""}
      </Text>
      <DialogFooter className="flex-wrap">
        {!answer && <Button onPress={reveal}><Text>Yanıtı göster</Text></Button>}
        <Button variant="secondary" onPress={again}><Text>Pasajı tekrar dinle</Text></Button>
        <Button variant={answer ? "primary" : "secondary"} onPress={resume}><Text>{final ? "Bitir" : "Sonraki pasaj"}</Text></Button>
        <Button variant="ghost" onPress={close}><Text>Şimdilik kapat</Text></Button>
      </DialogFooter>
    </DialogContent>
  );
}

function Evidence({ open, close, extras, readId }: { open: boolean; close: () => void; extras: { list: Extra[]; full: string | null; paras: { page: number }[][] }; readId: string }) {
  const [query, setQuery] = React.useState("");
  const [type, setType] = React.useState<"all" | "number" | "condition">("all");
  const [sample, setSample] = React.useState<Extra>();
  const q = query.toLowerCase().trim();
  const shown = extras.list.filter((row) => (type === "all" || row[type]) && (!q || (row.block.title + " " + row.point.text).toLowerCase().includes(q)));
  return (
    <Sheet open={open} onClose={() => { setSample(undefined); close(); }} title="Kayıt dışındaki alıntılar" description="Geniş özette seçilen ancak bu seste aynen geçmeyen ana metin alıntıları. Aynı fikir farklı sözlerle anlatılmış olabilir.">
      <Input placeholder="Alıntıda veya başlıkta ara" aria-label="Alıntıda veya başlıkta ara" value={query} onChangeText={(v) => { setSample(undefined); setQuery(v); }} />
      <Segments label="Alıntı türü" value={type} options={[["all", "Tümü"], ["number", "Sayı içeren"], ["condition", "Koşul ve karşıtlık"]] as const} onChange={(v) => { setSample(undefined); setType(v); }} />
      <Text variant="caption" role="status">{shown.length ? shown.length + " alıntı" : "Bu filtreye uyan alıntı yok."}</Text>
      {sample && extras.full && <Clip src={extras.full} from={sample.t!} to={sample.end!} label={"Tam kayıt · " + clock(sample.t!) + " – " + clock(sample.end!) + " · " + sample.block.title} />}
      {shown.map((row, i) => (
        <View key={i} className="gap-1 border-b border-line pb-3">
          {(i === 0 || shown[i - 1].block !== row.block) && <Text variant="h3">{row.block.title}</Text>}
          {row.point.status === "conflict" && <Text className="font-semibold text-on-surface-warning">Kaynakta farklı değerler var. İki konumu da kontrol et.</Text>}
          {row.point.contextOnly && <Text className="font-semibold">Denklemi sayfa üzerinden incele.</Text>}
          <Text className="text-reading">{row.point.text}</Text>
          <View className="flex-row flex-wrap gap-1">
            {[...new Set([row.src, ...row.point.src])].map((src) => {
              const page = extras.paras[src]?.[0]?.page;
              return page == null ? null : (
                <Button key={src} variant="link" size="sm" onPress={() => { close(); router.push({ pathname: "/read", params: { id: readId, full: "1", src: String(src) } }); }}><Text>Sayfa {page + 1}</Text></Button>
              );
            })}
            {row.t !== null && extras.full && <Button variant="secondary" size="sm" onPress={() => setSample(row)}><Text>Tam seste dinle · {clock(row.t)}</Text></Button>}
          </View>
        </View>
      ))}
    </Sheet>
  );
}

/** Tam kaydın bir aralığını çalar ve aralığın sonunda durur. */
function Clip({ src, from, to, label }: { src: string; from: number; to: number; label: string }) {
  const player: AudioPlayer = useAudioPlayer(media(src), { updateInterval: 250 });
  const status = useAudioPlayerStatus(player);
  React.useEffect(() => {
    if (status.isLoaded && status.currentTime < from - 1 && !status.playing) {
      player.seekTo(from);
      player.play();
    }
    if (status.playing && status.currentTime >= to) {
      player.pause();
      player.seekTo(from);
    }
  }, [status.isLoaded, status.currentTime, status.playing, from, to, player]);
  return (
    <View className="flex-row items-center gap-2 rounded-md bg-surface-3 p-2">
      <Button size="icon-sm" aria-label={status.playing ? "Duraklat" : "Oynat"} onPress={() => (status.playing ? player.pause() : player.play())}><Icon as={status.playing ? Pause : Play} /></Button>
      <Text variant="caption" className="flex-1">{label}</Text>
    </View>
  );
}

function Audit({ plan }: { plan: Plan }) {
  type A = { review: string[]; uncovered: number[]; goals: unknown[]; rescan?: { added?: number; unresolved?: unknown[] } };
  const audits = (plan.kind === "collection" ? (plan as unknown as { links: { audit?: A }[] }).links.map((x) => x.audit).filter(Boolean) : plan.audit ? [plan.audit] : []) as A[];
  if (!audits.length) return null;
  const sum = (f: (a: A) => number) => audits.reduce((n, a) => n + f(a), 0);
  const missingParts = audits.flatMap((a) => a.review);
  const added = sum((a) => a.rescan?.added || 0);
  const remaining = sum((a) => a.rescan?.unresolved?.length || 0);
  const written = plan.reading?.length ?? plan.groups.reduce((n, g) => n + (g.reading?.length || 0), 0);
  return (
    <Collapsible>
      <CollapsibleTrigger asChild>
        <Button variant="ghost" className="self-start"><Icon as={ChevronLeft} className="-rotate-90" /><Text>Özet nasıl tamamlandı?</Text></Button>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <Text>
          {"Yerel modeller toplam " + number(sum((a) => a.goals.length)) + " kaynak ifadesini denetledi. İlk turda " + number(sum((a) => a.uncovered[0])) +
            " ifade eksikti. Eklemelerden sonra bu sayı " + sum((a) => a.uncovered.at(-1)!) + " oldu. " + (added ? "İkinci taramada " + added + " cümle daha eklendi. " : "") +
            (remaining ? remaining + " ifade için kaynak kontrolü gerekiyor. " : "") + (written ? written + " ek not yalnızca yazılı olarak sunuluyor. " : "") +
            "Denetim seçili ifadelerle sınırlıdır." + (missingParts.length ? " Kaynak sayfalarından kontrol edilecek bölümler arasında " + missingParts.join(", ") + " var." : "")}
        </Text>
      </CollapsibleContent>
    </Collapsible>
  );
}

export default function ListenScreen() {
  const params = useLocalSearchParams<{ id?: string; edition?: string; t?: string; play?: string; chapter?: string }>();
  const lib = useJson<Library>("/api/v1/library");
  const id = params.id || lib.data?.rows.find((r) => lib.data?.listening[r.id])?.id;
  const edition = id === "whole" ? "topics" : params.edition === "topics" && lib.data?.topics[id ?? ""] ? "topics" : params.edition === "deep" && lib.data?.deep[id ?? ""]?.extra ? "deep" : "listen";
  const ready = !!id && (id === "whole" || !!lib.data);
  const record = useJson<Plan>(ready ? `/api/v1/records/${encodeURIComponent(id!)}?edition=${edition}` : null);
  const plan = record.data;
  const raw = params.t !== undefined ? Number(params.t) : NaN;
  const chapter = id === "whole" ? plan?.chapters?.find((c) => c.id === params.chapter) : undefined;
  const at = Number.isFinite(raw) && raw >= 0 ? raw : chapter?.start ?? null;
  if (record.error || lib.error)
    return (
      <View className="flex-1 bg-surface-1">
        <AppBar backTo="/" />
        <Wrap className="gap-3 py-6">
          <Notice tone="negative">Dinleme kaydı açılamadı. Kütüphaneden hazır bir kayıt seçebilirsin.</Notice>
          <Button className="self-start" onPress={() => router.replace("/")}><Text>Kütüphaneye dön</Text></Button>
        </Wrap>
      </View>
    );
  if (!plan)
    return (
      <View className="flex-1 bg-surface-1">
        <AppBar backTo="/" />
        <Wrap className="flex-row items-center gap-2 py-6"><Spinner /><Text role="status">{id === "whole" ? "Kitap bölümleri birleştiriliyor…" : "Pasajlar yükleniyor…"}</Text></Wrap>
      </View>
    );
  return <Player key={plan.fingerprint + edition} plan={plan} lib={lib.data} autoplay={params.play === "1"} at={at} edition={edition} />;
}
