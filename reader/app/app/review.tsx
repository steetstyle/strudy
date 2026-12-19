// Sahne incelemesi (reader/player/replay.html): tüm video derslerde yerel ölçümlerin özeti ve sahne listeleri.
import { Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Progress, Spinner, Text } from "@kit/ui-native";
import { router, useLocalSearchParams } from "expo-router";
import { ChevronDown, Play } from "lucide-react-native";
import * as React from "react";
import { ScrollView, View } from "react-native";
import { useJson } from "../src/server";
import { clock } from "../src/story";
import { AppBar, Notice, openExternal, Wrap } from "../src/ui";

type Count = Record<string, number>;
type Scene = {
  scene: number; time: number; reason?: string; preference?: string; secondOpinion?: string; eventVerdict?: string; eventCohort?: string; previouslyUnstable?: boolean;
  repairRounds?: number; improved?: boolean; quarter?: number; diagnosis?: string; holdoutMargin?: number; priorHoldoutMargin?: number; previousVideo?: string;
  votes?: Record<string, number>; eventVotes?: Record<string, number>;
};
type Report = {
  updated: string; verified: boolean;
  totals: {
    total: number; heard: number; checked: number; videos: number; pending: number; combined: number; combinedBefore: number; replaced: number;
    preference?: Count; reassessment?: Count; eventCohorts?: { inconclusive?: Count; original?: Count };
    conflicts?: { targets: number; changed: number; verified: number; heard: number };
    holdout?: { after: { positive: number; scenes: number; orderSensitive: number } }; fresh?: { after: { positive: number; scenes: number }; before: { positive: number } };
  };
  lessons: { document: string; title: string; checked: number; total: number; combined: number; combinedBefore: number; replaced: number; original?: string; edits: Scene[]; unresolved: Scene[] }[];
};
type Filter = false | true | "recent" | "inconclusive" | "original";
const reasons: Record<string, string> = { static: "Too little visible change", contradiction: "Motion conflict", unclear: "Uncertain match", similarity: "Weak visual match" };
const verdicts: Record<string, string> = { original: "Original preferred", revised: "Revision preferred", equal: "Tie", inconclusive: "Inconclusive" };
const signals: Record<string, string> = {
  visibleTerms: "readable terms", semanticMargin: "speech similarity", timing: "timing", movement: "movement", evidence: "claim support",
  eventSupport: "timed phrases", hardMatch: "similar sentence test", blindRetrieval: "blind descriptions", lessonRank: "lesson-wide retrieval",
};
const sum = (x?: Count) => (x ? Object.values(x).reduce((a, b) => a + b, 0) : 0);

function explanation(votes?: Record<string, number>) {
  const support = (d: number) => Object.entries(votes || {}).filter(([, v]) => v === d).map(([k]) => signals[k]);
  const revised = support(1);
  const original = support(-1);
  const lines: string[] = [];
  if (revised.length) lines.push("Revision favored by " + revised.join(", ") + ".");
  if (original.length) lines.push("Original favored by " + original.join(", ") + ".");
  if (revised.length && original.length) lines.push("Signals conflict.");
  else if (revised.length + original.length < 2) lines.push("Fewer than two stable signals.");
  return lines.join(" ");
}

export default function ReviewScreen() {
  const params = useLocalSearchParams<{ review?: string }>();
  const { data, error } = useJson<Report>("/api/v1/review", 20000);
  const [filter, setFilter] = React.useState<Filter>(params.review === "latest" ? "recent" : false);
  const [edits, showEdits] = React.useState(params.review === "latest");
  const choose = (f: Filter, e: boolean) => { setFilter(f); showEdits(e); };
  if (!data)
    return (
      <View className="flex-1 bg-surface-1">
        <AppBar backTo="/" title="Scene review" />
        <Wrap className="gap-3 py-6">{error ? <Notice tone="negative">Local measurements are unavailable. Retrying…</Notice> : <View className="flex-row gap-2"><Spinner /><Text>Reading local results…</Text></View>}</Wrap>
      </View>
    );
  const t = data.totals;
  const again = t.reassessment;
  const events = t.eventCohorts;
  const n = sum(events?.inconclusive);
  const m = sum(events?.original);
  const active = !t.conflicts && filter === "recent" ? false : filter;
  const reviewing = typeof active === "string";
  return (
    <View className="flex-1 bg-surface-1">
      <AppBar backTo="/" title="Scene review" />
      <ScrollView contentContainerClassName="pb-10">
        <Wrap className="gap-4 pt-4">
          <Text role="heading" aria-level={1} variant="h1">Scene review</Text>
          <Text role="status">{t.checked + " of " + t.total + " scenes checked · " + t.videos + " lessons · " + (data.verified ? "Verified cuts" : "Review in progress")}</Text>
          <Progress value={(t.checked / (t.total || 1)) * 100} aria-label="Checked scenes" />
          <View className="flex-row flex-wrap gap-2">
            {([["Audio reviewed", t.heard], ["Passed before", t.combinedBefore], ["Passing now", t.combined], ["Revised", t.replaced]] as const).map(([name, v]) => (
              <View key={name} className="min-w-32 flex-1 gap-1 rounded-md bg-surface-3 p-3"><Text variant="caption">{name}</Text><Text className="text-heading-md">{String(v)}</Text></View>
            ))}
          </View>
          <Text>The local model matches the diagram to one of two speech transcripts in both orders, then checks the motion. A second model compares the final sampled diagram with both transcripts. Both checks must pass. Captions are hidden. These checks cannot measure how much a viewer learns.</Text>
          {t.holdout && <Text>{"Across four fixed samples per scene, the correct speech ranked higher on average in " + t.holdout.after.positive + " of " + t.holdout.after.scenes + " scenes. Correct image order outscored reversed order in " + t.holdout.after.orderSensitive + "."}</Text>}
          {t.fresh && <Text>{"At four additional times per scene excluded from revision, the correct speech ranked higher in " + t.fresh.after.positive + " of " + t.fresh.after.scenes + " scenes on average, up against " + t.fresh.before.positive + " in the previous cut."}</Text>}
          {t.preference && <Text>{"Separate comparison in both display orders · " + t.preference.revised + " favored the revision, " + t.preference.original + " favored the original, " + ((t.preference.equal ?? 0) + (t.preference.inconclusive ?? 0)) + " had no stable preference, " + t.preference.pending + " pending."}</Text>}
          {t.conflicts && <Text>{t.conflicts.verified + " of " + t.conflicts.targets + " revisions passed against both earlier cuts. " + (t.conflicts.targets - t.conflicts.changed) + " edits were kept as published. Audio replayed for " + t.conflicts.heard + " scenes."}</Text>}
          {sum(again) > 0 && <Text>{sum(again) + " earlier comparisons changed with screen position. Scoring separately favored " + again!.revised + " revisions and " + again!.original + " originals. " + ((again!.inconclusive ?? 0) + (again!.equal ?? 0)) + " remain undecided."}</Text>}
          {(n > 0 || m > 0) && <Text>{"Of " + n + " undecided comparisons, " + events?.inconclusive?.revised + " favor the revision, " + events?.inconclusive?.original + " favor the original and " + events?.inconclusive?.inconclusive + " remain open. Of " + m + " retested edits, " + events?.original?.revised + " now favor the revision."}</Text>}
          <View role="group" aria-label="Scene lists" className="flex-row flex-wrap gap-2">
            <Button size="sm" variant={!edits ? "primary" : "secondary"} aria-pressed={!edits} onPress={() => choose(false, false)}><Text>{"Needs review · " + t.pending}</Text></Button>
            <Button size="sm" variant={edits && !active ? "primary" : "secondary"} aria-pressed={edits && !active} onPress={() => choose(false, true)}><Text>Edits</Text></Button>
            {sum(again) > 0 && <Button size="sm" variant={active === true ? "primary" : "secondary"} aria-pressed={active === true} onPress={() => choose(true, true)}><Text>Changed with position</Text></Button>}
            {n > 0 && <Button size="sm" variant={active === "inconclusive" ? "primary" : "secondary"} aria-pressed={active === "inconclusive"} onPress={() => choose("inconclusive", true)}><Text>{"Earlier undecided · " + n}</Text></Button>}
            {m > 0 && <Button size="sm" variant={active === "original" ? "primary" : "secondary"} aria-pressed={active === "original"} onPress={() => choose("original", true)}><Text>{"Retested edits · " + m}</Text></Button>}
            {t.conflicts && <Button size="sm" variant={active === "recent" ? "primary" : "secondary"} aria-pressed={active === "recent"} onPress={() => choose("recent", true)}><Text>{"Latest round · " + t.conflicts.targets}</Text></Button>}
          </View>
          {data.lessons.map((r) => {
            const scenes = active === "recent" ? r.edits.filter((x) => x.repairRounds) : reviewing ? r.edits.filter((x) => x.eventCohort === active) : active ? r.edits.filter((x) => x.previouslyUnstable) : edits ? r.edits : r.unresolved;
            if (reviewing && !scenes.length) return null;
            const play = (time?: number) => router.push({ pathname: "/lesson", params: { id: r.document, ...(time !== undefined ? { t: String(time) } : {}) } });
            return (
              <Collapsible key={r.document + String(active) + edits} defaultOpen={reviewing}>
                <CollapsibleTrigger asChild>
                  <Button variant="ghost" className="h-auto flex-col items-start py-2">
                    <View className="flex-row items-center gap-2"><Icon as={ChevronDown} /><Text className="font-semibold">{r.title}</Text></View>
                    <Text variant="caption">{r.checked === r.total ? r.combinedBefore + " → " + r.combined + " of " + r.total + " passed · " + r.replaced + " revised" : r.checked + " of " + r.total + " checked"}</Text>
                  </Button>
                </CollapsibleTrigger>
                <CollapsibleContent className="gap-2 pl-6">
                  <Button variant="link" className="self-start" onPress={() => play()}><Text>Play lesson</Text></Button>
                  {!scenes.length && <Text>{r.checked < r.total ? "Waiting for review." : "No scenes in this list."}</Text>}
                  {scenes.map((scene) => {
                    const verdict = reviewing ? scene.eventVerdict : active ? scene.secondOpinion : scene.preference;
                    return (
                      <View key={scene.scene} className="gap-1 border-b border-line pb-2">
                        <Button variant="secondary" size="sm" className="self-start" onPress={() => play(scene.time)}>
                          <Icon as={Play} /><Text>{clock(scene.time) + " · Scene " + scene.scene + " · " + (edits ? verdicts[verdict ?? ""] || "Revised" : reasons[scene.reason ?? ""] || "Check")}</Text>
                        </Button>
                        {edits && scene.secondOpinion && (
                          <View className="gap-1">
                            {scene.repairRounds ? <Text variant="caption">{scene.repairRounds + " rounds · " + (scene.improved ? "Improved" : "Still open") + " · Initial diagnosis in quarter " + scene.quarter + " — " + scene.diagnosis}</Text> : null}
                            <Text variant="caption">{active ? "Direct comparison · " + (verdicts[scene.preference ?? ""] || "Pending") : "Independent review · " + verdicts[scene.secondOpinion]}</Text>
                            {(scene.holdoutMargin ?? 1) <= 0 && <Text variant="caption" className="text-on-surface-warning">{"Check the early frames · The alternate sentence scored higher across the extra samples on average." + ((scene.priorHoldoutMargin ?? 0) > 0 ? " This changed after revision." : "")}</Text>}
                            {scene.secondOpinion !== "equal" && <Text variant="caption">{explanation(reviewing ? scene.eventVotes : scene.votes)}</Text>}
                            {scene.previousVideo && <Button variant="link" size="sm" className="self-start" onPress={() => openExternal(scene.previousVideo!)}><Text>Watch previous edit</Text></Button>}
                          </View>
                        )}
                        {edits && r.original && <Button variant="link" size="sm" className="self-start" onPress={() => openExternal(r.original!)}><Text>{"Compare original at " + clock(scene.time)}</Text></Button>}
                      </View>
                    );
                  })}
                </CollapsibleContent>
              </Collapsible>
            );
          })}
        </Wrap>
      </ScrollView>
    </View>
  );
}
