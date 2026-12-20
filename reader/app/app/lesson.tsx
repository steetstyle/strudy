// Makaleyi görsel anlatımla izle: bölüm rehberi, sahne adımları, kesitler,
// denetim paneli, hareket incelemesi ve bölüm alıştırması.
import { A2uiSurface } from "@kit/a2ui/native";
import { Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Progress, Spinner, Text } from "@kit/ui-native";
import { useEvent } from "expo";
import { router, useLocalSearchParams } from "expo-router";
import { useVideoPlayer, VideoView } from "expo-video";
import { ArrowLeft, ArrowUpRight, Captions, ChevronDown, Download, Film } from "lucide-react-native";
import * as React from "react";
import { AccessibilityInfo, ScrollView, View } from "react-native";
import { slideCaption } from "../src/slideCaption";
import { Quiz } from "../src/quiz";
import { InspectionPanel, type Inspection } from "../src/review";
import { media, useServer } from "../src/server";
import { clock, questions } from "../src/story";
import { request } from "../src/studio";
import { AppBar, Notice, openExternal, Picker, useSurface, Wrap } from "../src/ui";

type Motion = { video: string; poster: string; frames: number };
type Lesson = {
  illustrated?: boolean;
  revision?: string;
  longForm?: boolean;
  language?: string;
  review?: Inspection;
  motion?: Motion;
  priorMotion?: Motion & { scenes: number[]; initial: number; confirmed: number };
  motionReview?: { judge: string; rows: { scene: number; time: number; style: string; verdict: string }[] };
  title: string; video: string; poster: string; captions: string; duration: number; model: string;
  sections: { label: string; start: number; question: string; route: { index: number; label: string }[] }[];
  rows: {
    wordTrack?: { index: number; offset: number; start: number; end: number }[];
    speechTrack?: { fraction: number; endFraction?: number; offset?: number; text: string }[]; focusTrack?: { fraction: number; focus: string }[]; steps?: { fraction: number; focus: string }[]; label?: string; evidence?: string; start: number; end: number; text: string; page: number; src: number; section: number; emphasis: [number, number][] }[];
  audit: { sentences: number; cues: number; avError: number };
};
type Cut = "animated" | "revised" | "original" | "prior";

function Route({ lesson, part, seek }: { lesson: Lesson; part: number; seek: (t: number) => void }) {
  const route = lesson.sections[part].route;
  const message = React.useMemo(() => {
    const components: Record<string, unknown>[] = [];
    const children: string[] = [];
    for (const { index, label } of route) {
      const row = lesson.rows[index];
      const id = "point" + index;
      const span = row.emphasis[0];
      const words = row.text.split(/\s+/);
      const key = span ? words.slice(span[0], Math.min(span[0] + 6, span[1])).join(" ") : words.slice(0, 5).join(" ") + "…";
      children.push(id);
      components.push(
        { id, component: "Button", child: id + "Text", icon: "play", variant: "secondary", action: { event: { name: "jump", context: { index } } } },
        { id: id + "Text", component: "Text", text: clock(row.start) + " · " + label + " · " + key },
      );
    }
    components.unshift({ id: "root", component: "Column", gap: "sm", children });
    return { version: "1.0", createSurface: { surfaceId: "route", catalogId: "urn:kit:a2ui:catalog:v1", components, dataModel: {} } };
  }, [lesson, part, route]);
  const processor = useSurface(message, (name, context) => {
    if (name !== "jump") return;
    const point = route.find((p) => p.index === context.index);
    if (point) seek(lesson.rows[point.index].start);
  }, "en-US", [message]);
  return (
    <Collapsible>
      <CollapsibleTrigger asChild><Button variant="ghost" className="self-start"><Icon as={ChevronDown} /><Text>{"Section guide · " + route.length + " stops"}</Text></Button></CollapsibleTrigger>
      <CollapsibleContent className="gap-2">
        <Text>{lesson.sections[part].question}</Text>
        {processor && <A2uiSurface key={part} processor={processor} surfaceId="route" />}
      </CollapsibleContent>
    </Collapsible>
  );
}

function Screen({ lesson, restart, initial, reviewing, failed }: { lesson: Lesson; restart: () => void; initial: number; reviewing: boolean; failed: string }) {
  const [index, select] = React.useState(0);
  const [quiz, practice] = React.useState(false);
  const [inspecting, inspect] = React.useState(reviewing);
  const [cut, compare] = React.useState<Cut>(reviewing ? "revised" : "animated");
  const [hold, holdScene] = React.useState(false);
  const [captions, setCaptions] = React.useState(false);
  const time = React.useRef(initial);
  const resumePlay = React.useRef(false);
  const stoppedAt = React.useRef(-1);
  React.useEffect(() => {
    // Hareket azaltma açıksa animasyonlu kesit yerine durağan kesitle başlanır.
    AccessibilityInfo.isReduceMotionEnabled().then((r) => r && compare("revised")).catch(() => {});
  }, []);
  const local = lesson.illustrated;
  const review = lesson.review;
  const selected: Cut = cut === "animated" && !lesson.motion ? "revised" : cut;
  const before = selected === "original";
  const comparing = selected === "prior";
  const animated = selected === "animated" || comparing;
  const prior = lesson.priorMotion;
  const source = comparing ? prior : selected === "animated" ? lesson.motion : lesson;
  const versioned = (path: string) => lesson.revision ? path + (path.includes("?") ? "&" : "?") + "v=" + encodeURIComponent(lesson.revision) : path;
  const movie = (before && review ? review.original : source?.video) ?? versioned(lesson.video);
  const motionReport = animated ? lesson.motionReview : undefined;
  const flagged = motionReport?.rows.filter((r) => r.verdict !== "consistent") ?? [];
  const row = lesson.rows[index];
  const part = row?.section ?? 0;
  const section = lesson.sections[part];
  const quizItems = React.useMemo(() => {
    const lines = lesson.rows.filter((r) => r.section === part && r.emphasis.length);
    const scenes = lines.map((l) => {
      const [a, b] = l.emphasis[0];
      return { phrase: l.text.split(/\s+/).slice(a, b).join(" "), icon: "", fallback: false };
    });
    return questions({ lines, scenes, layout: "", style: "", image: "", video: null });
  }, [lesson, part]);

  const player = useVideoPlayer(media(movie), (p) => {
    p.timeUpdateEventInterval = lesson.rows[0]?.wordTrack ? 0.04 : 0.1;
  });
  const update = useEvent(player, "timeUpdate");
  const fraction = row ? ((update?.currentTime ?? row.start) - row.start) / Math.max(0.001, row.end - row.start) : 0;
  const activeSentence = row?.speechTrack?.reduce((at, cue, i) => fraction >= cue.fraction ? i : at, 0) ?? 0;
  const sentence = row?.speechTrack?.[activeSentence];
  const spoken = sentence && (fraction < sentence.fraction || fraction >= (sentence.endFraction ?? 1))
    ? undefined : sentence?.text ?? row?.text;
  const elapsed = (update?.currentTime ?? 0) - (row?.start ?? 0);
  const currentWord = row?.wordTrack?.find(w => elapsed >= w.start && elapsed < w.end);
  const wordIndex = currentWord?.index;
  const wordStyle = { backgroundColor: "#ffdf8a", color: "#172036" };
  const slide = !!row?.wordTrack;
  const lastWord = captions && slide && !currentWord
    ? row.wordTrack?.reduce((pos, w) => elapsed >= w.start ? w.offset : pos, 0) : 0;
  const base = sentence?.offset ?? 0;
  const group = captions && slide && spoken
    ? slideCaption(spoken, (currentWord?.offset ?? lastWord ?? 0) - base)
    : { start: 0, text: spoken ?? "" };
  const captionOffset = currentWord ? currentWord.offset - base - group.start : -1;
  const captionWord = captionOffset >= 0 ? group.text.slice(captionOffset).match(/^\S+/)?.[0] : undefined;
  const activeFocus = row?.focusTrack?.reduce((at, cue) => fraction >= cue.fraction ? cue.focus : at, "");
  const activeStep = (row?.steps ?? []).reduce((at, step, i) =>
    (update?.currentTime ?? 0) >= row.start + step.fraction * (row.end - row.start) ? i : at, 0);
  const status = useEvent(player, "statusChange");
  const playing = useEvent(player, "playingChange");
  function tick(t: number) {
    time.current = t;
    select(Math.max(0, lesson.rows.filter((r) => r.start <= t + 0.002).length - 1));
  }
  function seek(t: number) {
    stoppedAt.current = -1;
    player.currentTime = t;
    tick(t);
  }
  // Browsers emit another ready event after a seek. Restore once per player
  // so seeking to a section cannot continuously restart the same frame.
  const restored = React.useRef<typeof player | null>(null);
  React.useEffect(() => {
    if (player.status !== "readyToPlay" || restored.current === player) return;
    restored.current = player;
    if (time.current > 0 && time.current < lesson.duration) seek(time.current);
    if (resumePlay.current) {
      resumePlay.current = false;
      player.play();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status?.status, player]);
  React.useEffect(() => {
    const t = update?.currentTime;
    if (t === undefined) return;
    if (hold && row && player.playing && t >= row.end && t < row.end + 0.42) {
      player.pause();
      seek(Math.max(row.start, row.end - 0.04));
      stoppedAt.current = index;
    } else tick(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [update?.currentTime]);
  React.useEffect(() => {
    if (playing?.isPlaying && hold && stoppedAt.current === index && lesson.rows[index + 1]) seek(lesson.rows[index + 1].start);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing?.isPlaying]);

  function switchCut(next: Cut) {
    if (selected === next) return;
    time.current = player.currentTime;
    resumePlay.current = player.playing;
    player.pause();
    compare(next);
  }
  function locateScene(i: number, cue?: number) {
    player.pause();
    seek(cue === undefined ? lesson.rows[i].start + 0.035 : Math.max(lesson.rows[i].start, cue + 0.01));
  }
  const doc = useLocalSearchParams<{ id: string }>().id;
  const detail = { pathname: "/studio" as const, params: { id: doc, edition: "topics", t: String(row?.start ?? 0) } };
  if (quiz) return <Wrap className="py-4"><Quiz items={quizItems} end={() => practice(false)} /></Wrap>;
  return (
    <View className={lesson.longForm ? "mx-auto w-full max-w-screen-2xl gap-5 px-5 pt-5 lg:flex-row" : "mx-auto w-full max-w-5xl gap-5 px-4 pt-4 md:flex-row"}>
      <View className="flex-1 gap-3">
        {review && (
          <View className="flex-row flex-wrap items-center justify-between gap-2">
            <View role="group" aria-label="Video version" className="flex-row flex-wrap gap-2">
              {lesson.motion && <Button size="sm" variant={animated ? "primary" : "secondary"} aria-pressed={animated} onPress={() => { inspect(false); switchCut("animated"); }}><Text>{comparing ? "Earlier animation" : "Animated"}</Text></Button>}
              <Button size="sm" variant={selected === "revised" ? "primary" : "secondary"} aria-pressed={selected === "revised"} onPress={() => switchCut("revised")}><Text>Revised</Text></Button>
              <Button size="sm" variant={before ? "primary" : "secondary"} aria-pressed={before} onPress={() => switchCut("original")}><Text>Original</Text></Button>
            </View>
            <Button size="sm" variant="outline" aria-pressed={inspecting} onPress={() => { if (animated) switchCut("revised"); inspect(!inspecting); }}>
              <Text>{(inspecting ? "Back to lesson" : animated ? "Still review" : "Review") + (!inspecting && review.pending > 0 ? " · " + review.pending : "")}</Text>
            </Button>
          </View>
        )}
        <View>
          <VideoView key={movie} player={player} nativeControls contentFit="contain" style={{ width: "100%", aspectRatio: 16 / 9 }} accessibilityLabel={local ? lesson.title : "Narrated paper"} />
          {captions && row && (slide || spoken) && (
            <View pointerEvents="none" className={slide ? "min-h-16 items-center justify-center bg-inverse" : "absolute bottom-12 left-4 right-4 items-center"}>
              <Text className="rounded-sm bg-inverse px-2 py-1 text-center text-on-inverse">
                {captionWord ? <>{group.text.slice(0, captionOffset)}<Text style={wordStyle}>{captionWord}</Text>{group.text.slice(captionOffset + captionWord.length)}</> : group.text}
              </Text>
            </View>
          )}
        </View>
        <View className="flex-row items-center gap-3" aria-label={local ? "Ders ilerlemesi" : "Scene progress"}>
          <Text variant="caption">{index + 1 + " / " + lesson.rows.length}</Text>
          <Progress className="flex-1" value={((index + 1) / lesson.rows.length) * 100} aria-label={local ? "Ders ilerlemesi" : "Scene progress"} />
          <Button size="sm" variant={hold ? "primary" : "secondary"} aria-pressed={hold} onPress={() => holdScene(!hold)}><Text>{local ? "Anlatım sonunda dur" : "Pause after sentence"}</Text></Button>
          <Button size="icon-sm" variant={captions ? "primary" : "secondary"} aria-label={local ? "Altyazı göster" : "English captions"} aria-pressed={captions} onPress={() => setCaptions(!captions)}><Icon as={Captions} /></Button>
        </View>
        <View className="flex-row flex-wrap gap-2">
          <Button variant="secondary" disabled={!index} onPress={() => seek(lesson.rows[index - 1].start + 0.035)}><Text>{local ? "← Önceki" : "← Previous"}</Text></Button>
          <Button variant="secondary" onPress={() => { seek(row.start + (local ? 0.05 : 0)); player.play(); }}><Text>{local ? "Tekrar dinle" : "Replay"}</Text></Button>
          <Button variant="secondary" disabled={index === lesson.rows.length - 1} onPress={() => seek(lesson.rows[index + 1].start + 0.035)}><Text>{local ? "Sonraki →" : "Next →"}</Text></Button>
        </View>
      </View>
      <View className={lesson.longForm ? "gap-3 lg:w-80" : "gap-3 md:w-96"}>
        {review && inspecting ? (
          <InspectionPanel review={review} rows={lesson.rows} at={index} jump={locateScene} original={before} />
        ) : (
          <>
            <Text role="heading" aria-level={1} variant="h2">{lesson.title}</Text>
            {!local && !review && <Button variant="secondary" onPress={restart}><Text>Review audio and visuals</Text></Button>}
            {failed ? <Notice tone="negative">{failed}</Notice> : null}
            <View className="flex-row items-center gap-2"><Icon as={Film} size={16} /><Text>{clock(lesson.duration) + " · " + lesson.sections.length + (local ? " bölüm" : " sections")}</Text></View>
            {motionReport && (
              <Collapsible>
                <CollapsibleTrigger asChild><Button variant="ghost" className="self-start"><Icon as={ChevronDown} /><Text>{"Motion review · " + flagged.length + " flagged in " + motionReport.rows.length + " checks"}</Text></Button></CollapsibleTrigger>
                <CollapsibleContent className="gap-2">
                  {prior && (
                    <>
                      <Text>{prior.scenes.length + " animations revised · " + prior.confirmed + " confirmed on replay. The local model compared the speech with a different sentence in both orders."}</Text>
                      <View role="group" aria-label="Compare animations" className="flex-row gap-2">
                        <Button size="sm" variant={comparing ? "primary" : "secondary"} aria-pressed={comparing} onPress={() => switchCut("prior")}><Text>Before repair</Text></Button>
                        <Button size="sm" variant={!comparing ? "primary" : "secondary"} aria-pressed={!comparing} onPress={() => switchCut("animated")}><Text>After repair</Text></Button>
                      </View>
                      <Picker label="Revised scenes" placeholder="Jump to a repair" value={prior.scenes.includes(index + 1) ? String(index + 1) : ""}
                        options={prior.scenes.map((n) => ({ value: String(n), label: clock(lesson.rows[n - 1].start) + " · Scene " + n }))} onChange={(v) => locateScene(Number(v) - 1)} />
                    </>
                  )}
                  <Text>{motionReport.judge + " compared three frames with the speech in each sampled scene. Flags refer to the latest cut."}</Text>
                  {flagged.map((r) => (
                    <Button key={r.scene} variant="secondary" size="sm" className="self-start" onPress={() => locateScene(r.scene - 1, Math.max(lesson.rows[r.scene - 1].start, r.time - 0.55))}>
                      <Text>{clock(r.time) + " · Scene " + r.scene + " · " + r.verdict}</Text>
                    </Button>
                  ))}
                </CollapsibleContent>
              </Collapsible>
            )}
            {local && lesson.longForm ? (
              <Picker label="Bölüme git" value={String(part)}
                options={lesson.sections.map((s, i) => ({ value: String(i), label: clock(s.start) + " · " + s.label }))}
                onChange={(v) => { seek(lesson.sections[Number(v)].start + 0.05); player.play(); }} />
            ) : local ? (
              <View className="gap-1">
                {lesson.sections.map((segment, i) => (
                  <Button key={segment.start} variant={part === i ? "primary" : "secondary"}
                    aria-pressed={part === i} className="justify-start"
                    onPress={() => { seek(segment.start + 0.05); player.play(); }}>
                    <Text>{clock(segment.start) + "   " + segment.label}</Text>
                  </Button>
                ))}
              </View>
            ) : <Picker label="Jump to section" value={String(part)} options={lesson.sections.map((s, i) => ({ value: String(i), label: clock(s.start) + " · " + s.label }))} onChange={(v) => seek(lesson.sections[Number(v)].start)} />}
            {row?.steps && (
              <View className="gap-1">
                {row.steps.map((step, i) => (
                  <Button key={i} variant={i === activeStep ? "primary" : "secondary"} size="sm"
                    aria-pressed={i === activeStep} onPress={() => {
                      seek(row.start + step.fraction * (row.end - row.start) + 0.025);
                      player.play();
                    }}>
                    <Text numberOfLines={1}>{(i+1) + "   " + step.focus}</Text>
                  </Button>
                ))}
              </View>
            )}
            {row && (
              <View className="gap-1 rounded-md bg-surface-3 p-3">
                {lesson.longForm ? <Text variant="caption">{row.focusTrack ? "Sayfa " + row.page + (activeFocus ? " · " + activeFocus : "") : row.label}</Text> :
                local ? <Text variant="caption">{row.page ? "Kaynak · PDF s. " + row.page : "Örnek soru"}</Text> :
                <Button variant="link" className="self-start" onPress={() => router.push({ pathname: "/read", params: { id: doc, full: "1", src: String(row.src) } })}>
                  <Text>{"Open source · p. " + row.page}</Text><Icon as={ArrowUpRight} />
                </Button>}
                <Text className="text-reading">
                  {row.speechTrack?.length && !row.wordTrack ? row.speechTrack.map((cue, i) => (
                    <Text key={i} className={"text-reading " + (i === activeSentence ? "font-semibold text-on-surface-brand" : "")}>{cue.text + " "}</Text>
                  )) : row.text.split(/\s+/).map((w, i) => (
                    <Text key={i} style={i === wordIndex ? wordStyle : undefined} className={"text-reading " + (row.emphasis.some(([a, b]) => a <= i && i < b) ? "font-semibold text-on-surface-brand" : "")}>{w + " "}</Text>
                  ))}
                </Text>
              </View>
            )}
            {local && row?.evidence && (
              <Collapsible>
                <CollapsibleTrigger asChild>
                  <Button size="sm" variant="secondary"><Icon as={ChevronDown} /><Text>Kaynak cümleyi göster</Text></Button>
                </CollapsibleTrigger>
                <CollapsibleContent><Text selectable>{row.evidence}</Text></CollapsibleContent>
              </Collapsible>
            )}
            {section?.route?.length > 0 && <Route lesson={lesson} part={part} seek={(t) => { seek(t); player.play(); }} />}
            {quizItems.length > 0 && <Button variant="secondary" onPress={() => practice(true)}><Text>{"Practice this section · " + quizItems.length + " questions"}</Text></Button>}
            {!local && <Button variant="secondary" onPress={() => router.push(detail)}><Text>Map this passage</Text><Icon as={ArrowUpRight} /></Button>}
            <View className="flex-row flex-wrap gap-2">
              <Button variant="ghost" size="sm" onPress={() => openExternal(movie, doc + ".mp4")}><Icon as={Download} /><Text>MP4</Text></Button>
              <Button variant="ghost" size="sm" onPress={() => openExternal(versioned(lesson.captions), doc + ".vtt")}><Icon as={Download} /><Text>{local ? "Altyazı" : "Captions"}</Text></Button>
            </View>
            {local ? <Text variant="caption">{lesson.model}</Text> : <Collapsible>
              <CollapsibleTrigger asChild><Button variant="ghost" className="self-start"><Icon as={ChevronDown} /><Text>Production details</Text></Button></CollapsibleTrigger>
              <CollapsibleContent>
                <Text>{lesson.model + " · " + lesson.rows.length + " sentences from the extended summary and " + (animated ? (comparing ? prior?.frames : lesson.motion?.frames) + " frames" : lesson.audit.cues + " visual cues") + ". English narration with optional captions."}</Text>
              </CollapsibleContent>
            </Collapsible>}
          </>
        )}
      </View>
    </View>
  );
}

export default function LessonScreen() {
  const params = useLocalSearchParams<{ id?: string; t?: string; review?: string }>();
  const source = { id: params.id ?? "", edition: "topics" };
  const { health } = useServer();
  const [lesson, ready] = React.useState<Lesson>();
  const [progress, update] = React.useState("Opening lesson…");
  const [error, fail] = React.useState("");
  const timer = React.useRef<ReturnType<typeof setTimeout>>(undefined);
  const check = React.useCallback(async (start = false) => {
    fail("");
    try {
      const result = await request<{ lesson?: Lesson; progress?: string; failed?: boolean }>(source, start ? "produce" : "lesson");
      if (result.lesson) {
        ready(result.lesson);
        update("");
        if (result.failed) fail("Local review failed. Showing the previous version.");
        return;
      }
      update(result.progress || "");
      if (result.failed) fail("Lesson generation failed. Check Ollama, the model, FFmpeg and free disk space.");
      if (result.progress) timer.current = setTimeout(() => check(), 2200);
    } catch (e) {
      fail((e as Error).message);
      update("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source.id]);
  React.useEffect(() => {
    check();
    return () => clearTimeout(timer.current);
  }, [check]);
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/">
        {lesson?.illustrated ? <Text>{lesson.longForm ? "Ayrıntılı anlatım · " + (lesson.language ?? "tr").toUpperCase() : "Türkçe video ders"}</Text> : <Button variant="ghost" size="sm" onPress={() => router.push({ pathname: "/studio", params: { id: source.id, edition: "topics" } })}><Icon as={ArrowLeft} /><Text>Passage studio</Text></Button>}
      </AppBar>
      <ScrollView contentContainerClassName="pb-10">
        {!lesson ? (
          <Wrap className="gap-3 py-4">
            <Text role="heading" aria-level={1} variant="h1">Video lesson</Text>
            {progress ? (
              <View role="status" className="flex-row items-center gap-2"><Spinner /><Text>{progress}</Text></View>
            ) : (
              <>
                <Text>The local model turns the extended summary into scenes. This can take several minutes.</Text>
                {error ? <Notice tone="negative">{error}</Notice> : null}
                {health?.generation ? (
                  <Button className="self-start" onPress={() => { update("Starting…"); check(true); }}><Text>Create video lesson</Text></Button>
                ) : (
                  <Notice>Bu kayıt için video ders henüz yayınlanmadı. Dersi yerel bilgisayarda üretip reader/publish.py ile yayına ekleyebilirsin.</Notice>
                )}
              </>
            )}
          </Wrap>
        ) : (
          <Screen key={lesson.revision ?? lesson.video} lesson={lesson} initial={Math.max(0, Number(params.t) || 0)} reviewing={params.review === "1"} failed={error}
            restart={() => { ready(undefined); update("Starting review…"); check(true); }} />
        )}
      </ScrollView>
    </View>
  );
}
