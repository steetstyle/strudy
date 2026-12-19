// Görsel stüdyo (reader/ui/src/studio.tsx, Studio): pasaj seç, kavram şeması çiz, anlatımla videoya dönüştür, kendini dene.
import { A2uiSurface, DecisionFlow } from "@kit/a2ui/native";
import { Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Spinner, Text } from "@kit/ui-native";
import { useEvent } from "expo";
import { router, useLocalSearchParams } from "expo-router";
import { useVideoPlayer, VideoView } from "expo-video";
import { ArrowLeft, ArrowUpRight, AudioLines, Download, Film, Image as ImageIcon } from "lucide-react-native";
import * as React from "react";
import { Image, ScrollView, View } from "react-native";
import tokens from "../src/illustration.tokens.json";
import Svg, { Circle, Ellipse, G, Path } from "react-native-svg";
import { Quiz } from "../src/quiz";
import { media, useServer } from "../src/server";
import * as store from "../src/store";
import { clock, modes, questions, storySurface, type Mode, type Story } from "../src/story";
import { request, type Source } from "../src/studio";
import { AppBar, Notice, openExternal, Picker, useSurface, Wrap } from "../src/ui";

type Part = { label: string; start: number; end: number };
type Catalog = { parts: Part[]; fingerprint: string; title: string; model: string; kind: string };
type Run = (action: string, mode: Mode, index: number) => void;
const layoutKey = (catalog: Catalog, n: number) => "strudy:layout:" + catalog.fingerprint + ":" + n;

function Controls({ story, selected, run, explain }: { story?: Story; selected: Mode; run: Run; explain: boolean }) {
  const processor = useSurface(storySurface(story, selected), (name, context) => {
    const style = modes.find((m) => m === context.mode);
    if (style) run(name, style, Number(context.index));
  }, "en-US", [story, selected]);
  if (!processor) return null;
  return (
    <>
      <A2uiSurface processor={processor} surfaceId="story" />
      {explain && (
        <Collapsible>
          <CollapsibleTrigger asChild><Button variant="ghost" className="self-start"><Text>Decision flow</Text></Button></CollapsibleTrigger>
          <CollapsibleContent><DecisionFlow processor={processor} surfaceId="story" locale="en-US" /></CollapsibleContent>
        </Collapsible>
      )}
    </>
  );
}

function Movie({ src, seek, onTime }: { src: string; seek: React.RefObject<((t: number) => void) | null>; onTime: (t: number) => void }) {
  const player = useVideoPlayer(media(src), (p) => {
    p.timeUpdateEventInterval = 0.2;
  });
  const update = useEvent(player, "timeUpdate");
  React.useEffect(() => {
    if (update) onTime(update.currentTime);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [update?.currentTime]);
  React.useImperativeHandle(seek, () => (t: number) => {
    player.currentTime = t;
    player.play();
  }, [player]);
  return <VideoView player={player} nativeControls contentFit="contain" style={{ width: "100%", aspectRatio: 9 / 16, maxHeight: 640 }} accessibilityLabel="Narrated concept video" />;
}

function BlankPlate() {
  return (
    <View aria-hidden className="items-center justify-center rounded-lg bg-surface-3 p-6">
      <Svg viewBox="0 0 320 200" width="100%" height={220}>
        {[0, 60, 120, 180, 240, 300].map((angle, i) => (
          <G key={angle} transform={`rotate(${angle} 160 100)`}>
            <Ellipse cx={160} cy={100} rx={121} ry={43} stroke={tokens.orbit.line} opacity={0.4} fill="none" transform="rotate(25 160 100)" />
            <Path d="M160 100h84" stroke={tokens.orbit.line} />
            <Circle cx={244} cy={100} r={7 + i * 1.7} fill={tokens.orbit.line} />
          </G>
        ))}
        <Circle cx={160} cy={100} r={30} fill={tokens.orbit.core} />
      </Svg>
    </View>
  );
}

export default function StudioScreen() {
  const params = useLocalSearchParams<{ id?: string; edition?: string; t?: string; decisions?: string }>();
  const source: Source = { id: params.id ?? "", edition: params.edition || "topics" };
  const { health } = useServer();
  const [catalog, load] = React.useState<Catalog>();
  const [part, choose] = React.useState(0);
  const [story, show] = React.useState<Story>();
  const [selected, setMode] = React.useState<Mode>("auto");
  const [video, watch] = React.useState(false);
  const [index, focus] = React.useState(0);
  const [busy, status] = React.useState("Loading passages…");
  const [error, fail] = React.useState("");
  const [quiz, practice] = React.useState(false);
  const items = React.useMemo(() => (story ? questions(story) : []), [story]);
  const seekVideo = React.useRef<((t: number) => void) | null>(null);
  const pending = React.useRef<number | null>(null);
  const segment = catalog?.parts[part];

  async function selectItem(data: Catalog, n: number) {
    const style = modes.find((m) => m === store.get<string>(layoutKey(data, n), "")) ?? "auto";
    pending.current = null;
    choose(n); show(undefined); focus(0); setMode(style); watch(false); fail(""); status("Finding recording…");
    router.setParams({ t: String(data.parts[n].start) });
    try {
      const existing = await request<Story>(source, "inspect", { fingerprint: data.fingerprint, part: n, style });
      if (existing.image) show(existing);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      status("");
    }
  }
  React.useEffect(() => {
    request<Catalog>(source, "catalog")
      .then((c) => {
        const t = Number(params.t) || 0;
        const n = Math.max(0, c.parts.filter((p) => p.start <= t + 0.002).length - 1);
        load(c);
        return selectItem(c, n);
      })
      .catch((e: Error) => { fail(e.message); status(""); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source.id, source.edition]);

  function jump(i: number) {
    focus(i);
    if (!story?.video) return;
    const time = story.lines[i].start - story.lines[0].start;
    if (!video) { pending.current = time; watch(true); }
    else seekVideo.current?.(time);
  }
  const run: Run = async (action, mode, i) => {
    if (busy || !catalog) return;
    if (action === "seek" && story?.scenes[i]) return jump(i);
    if (action === "watch" && story?.video) return jump(0);
    if (action !== "draw" && action !== "video") return;
    status(action === "draw" ? "Drawing concepts…" : "Syncing scenes to speech…");
    fail("");
    try {
      const data = await request<Story>(source, action, { part, style: mode, fingerprint: catalog.fingerprint });
      store.set(layoutKey(catalog, part), mode);
      setMode(mode); show(data); watch(action === "video"); focus(0);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      status("");
    }
  };
  React.useEffect(() => {
    if (video && pending.current !== null && seekVideo.current) {
      const t = pending.current;
      pending.current = null;
      setTimeout(() => seekVideo.current?.(t), 300);
    }
  }, [video]);

  const line = story?.lines[index];
  const download = video ? story?.video : story?.image;
  const listen = { pathname: "/listen" as const, params: { id: source.id, edition: source.edition, t: String(line?.start ?? segment?.start ?? 0) } };
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/">
        <Button variant="ghost" size="sm" onPress={() => router.push(listen)}><Icon as={ArrowLeft} /><Text>Back to audio</Text></Button>
      </AppBar>
      <ScrollView contentContainerClassName="pb-10">
        <Wrap className="gap-5 pt-4 md:flex-row">
          {quiz ? (
            <View className="flex-1"><Quiz items={items} end={() => practice(false)} /></View>
          ) : (
            <>
              <View className="gap-3 md:w-96">
                <Text role="heading" aria-level={1} variant="h1">Visual studio</Text>
                {health && !health.generation && <Notice>Bu sunucu yayın modunda. Hazır görseller ve videolar gösterilir. Yeni üretim yerel bilgisayarda yapılır.</Notice>}
                {catalog && segment && (
                  <>
                    <Text className="text-on-surface-subtle">{catalog.title}</Text>
                    {catalog.kind === "paper" && (
                      <Button variant="secondary" className="self-start" onPress={() => router.push({ pathname: "/lesson", params: { id: source.id } })}><Icon as={Film} /><Text>Watch the full lesson</Text></Button>
                    )}
                    <Picker label="Choose a passage" value={String(part)} disabled={!!busy}
                      options={catalog.parts.map((p, i) => ({ value: String(i), label: i + 1 + ". " + p.label + " · " + Math.ceil(p.end - p.start) + " s" }))}
                      onChange={(v) => selectItem(catalog, Number(v))} />
                    <View className="flex-row items-center gap-2">
                      <Icon as={AudioLines} size={16} />
                      <Text>{clock(segment.start) + " – " + clock(segment.end)}</Text>
                      <Text variant="caption">{catalog.model + (health?.generation ? " · Local" : "")}</Text>
                    </View>
                    {!story && <Text>Draw the concepts, then animate them to the narration.</Text>}
                    <View pointerEvents={busy ? "none" : "auto"} className={busy ? "opacity-60" : ""}>
                      <Controls run={run} selected={selected} story={story} explain={params.decisions === "1"} />
                    </View>
                    {items.length > 0 && <Button variant="secondary" disabled={!!busy} onPress={() => practice(true)}><Text>{"Quick quiz · " + items.length + " questions"}</Text></Button>}
                  </>
                )}
                {busy ? <View role="status" className="flex-row items-center gap-2"><Spinner /><Text>{busy}</Text></View> : null}
                {error ? <Notice tone="negative">{error}</Notice> : null}
              </View>
              <View className="flex-1 gap-3" aria-label="Generated media">
                {story && segment && line ? (
                  <>
                    <View className="flex-row flex-wrap gap-2">
                      <Button size="sm" variant={!video ? "primary" : "secondary"} aria-pressed={!video} onPress={() => watch(false)}><Icon as={ImageIcon} /><Text>{story.layout === "orbit" ? "Map" : "Flow"}</Text></Button>
                      {story.video && <Button size="sm" variant={video ? "primary" : "secondary"} aria-pressed={video} onPress={() => watch(true)}><Icon as={Film} /><Text>Video</Text></Button>}
                      {download && <Button size="sm" variant="ghost" onPress={() => openExternal(download, source.id + "-" + (part + 1) + "-" + story.layout + (video ? ".mp4" : ".png"))}><Icon as={Download} /><Text>{video ? "MP4" : "PNG"}</Text></Button>}
                    </View>
                    {video && story.video ? (
                      <Movie key={story.video} src={story.video} seek={seekVideo} onTime={(t) => focus(Math.max(0, story.lines.filter((r) => r.start <= segment.start + t + 0.002).length - 1))} />
                    ) : (
                      <Image source={media(story.image)} style={{ width: "100%", aspectRatio: 9 / 16, maxHeight: 640 }} resizeMode="contain" accessibilityLabel={story.scenes.map((s) => s.phrase).join(", ")} />
                    )}
                    <View className="gap-1 rounded-md bg-surface-3 p-3">
                      <Button variant="link" className="self-start" onPress={() => router.push({ ...listen, params: { ...listen.params, t: String(line.start), play: "1" } })}>
                        <Text>{clock(line.start) + " · Listen to source"}</Text><Icon as={ArrowUpRight} />
                      </Button>
                      <Text className="text-reading">{line.text}</Text>
                      {story.scenes[index]?.fallback && <Text variant="caption">The suggested label was missing from the source. Showing the recorded wording.</Text>}
                    </View>
                  </>
                ) : (
                  <BlankPlate />
                )}
              </View>
            </>
          )}
        </Wrap>
      </ScrollView>
    </View>
  );
}
