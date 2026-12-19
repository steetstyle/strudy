import { Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Text } from "@kit/ui-native";
import { ChevronDown, ChevronRight, CircleAlert, Layers, ScanEye } from "lucide-react-native";
import * as React from "react";
import { Pressable, View } from "react-native";
import { clock } from "./story";
import { Segments } from "./ui";

export type Rating = { flags: string[]; frames: number; verdict: string; recall: number; cue: number };
export type Inspection = {
  model: string; original: string; frames: number; changed: number; pending: number; initialFrames: number;
  secondPass?: { accepted: boolean; priorPending: number; candidatePending: number };
  rows: { changed: boolean; before: Rating; intermediate?: Rating; after: Rating }[];
};
const labels: Record<string, string> = {
  layout: "Layout may not fit the claim", symbol: "Visual cue may not match the concept", excerpt: "Disconnected labels", weak_link: "Weak link to narration",
  neighbor: "Closer to another sentence", fragment: "Fragmented explanation", off_topic: "Possible topic mismatch", unreadable: "Unreadable visual",
  missing_relation: "Unclear relationship", missing_words: "Missing key terms", timing: "Timing mismatch", audio: "Check audio", blank: "Low contrast",
};
const reason = (codes: string[]) => codes.map((c) => labels[c] || c).join(" · ");
type Line = { start: number; text: string; page: number };

export function InspectionPanel({ review, rows, at, jump, original }: { review: Inspection; rows: Line[]; at: number; jump: (i: number, time?: number) => void; original: boolean }) {
  const [mode, filter] = React.useState<"pending" | "changed" | "all">(review.pending ? "pending" : "changed");
  const line = review.rows[at];
  const selected = original ? line.before : line.after;
  const items = review.rows.map((r, i) => ({ ...r, i })).filter((r) => mode === "all" || (mode === "changed" ? r.changed : r.after.flags.length > 0));
  return (
    <View className="gap-3">
      <View className="flex-row gap-2">
        {([[ScanEye, rows.length, "Scenes"], [Layers, review.changed, "Redrawn"], [CircleAlert, review.pending, "Flagged"]] as const).map(([I, n, label]) => (
          <View key={label} className="flex-1 items-center gap-1 rounded-md bg-surface-3 p-2">
            <Icon as={I} /><Text className="text-heading-sm">{String(n)}</Text><Text variant="caption">{label}</Text>
          </View>
        ))}
      </View>
      <View aria-live="polite" className="gap-1 rounded-md border border-line p-3">
        <Text className="font-semibold">{clock(rows[at].start) + " · Scene " + (at + 1) + " · " + (line.changed ? "Redrawn" : "Original retained")}</Text>
        {!!line.before.flags.length && <Text>{"Original · " + reason(line.before.flags)}</Text>}
        {!!line.intermediate?.flags.length && <Text>{"First edit · " + reason(line.intermediate.flags)}</Text>}
        <Text>{"Revised · " + (line.after.flags.length ? reason(line.after.flags) : "No flags in the latest review.")}</Text>
        <Button variant="secondary" size="sm" className="self-start" onPress={() => jump(at, selected.cue)}>
          <Icon as={ScanEye} /><Text>{"Inspect " + (original ? "original" : "revised") + " frame at " + clock(selected.cue)}</Text>
        </Button>
        <Text className="text-reading">{rows[at].text}</Text>
      </View>
      <Segments label="Review filter" value={mode} options={[["pending", "Flagged"], ["changed", "Redrawn"], ["all", "All"]] as const} onChange={filter} />
      <View>
        {!items.length && <Text>No scenes match this filter.</Text>}
        {items.map((r) => (
          <Pressable key={r.i} role="button" aria-current={r.i === at || undefined} onPress={() => jump(r.i)} className={"flex-row items-center gap-3 border-b border-line py-2 " + (r.i === at ? "bg-selected" : "")}>
            <Text variant="caption" className="w-12">{clock(rows[r.i].start)}</Text>
            <View className="flex-1">
              <Text className="font-semibold">{r.after.flags.length ? reason(r.after.flags) : r.changed ? "Redrawn" : "Reviewed"}</Text>
              <Text variant="caption" numberOfLines={2}>{rows[r.i].text}</Text>
            </View>
            <Icon as={ChevronRight} />
          </Pressable>
        ))}
      </View>
      <Collapsible>
        <CollapsibleTrigger asChild><Button variant="ghost" className="self-start"><Icon as={ChevronDown} /><Text>How was this checked?</Text></Button></CollapsibleTrigger>
        <CollapsibleContent className="gap-2">
          {review.secondPass && (
            <Text>
              {"The first edit left " + review.secondPass.priorPending + " flagged scenes. The second left " + review.secondPass.candidatePending + ". " +
                (review.secondPass.accepted ? "The second edit was selected." : "The first edit was retained.") + " A final check covered units and negative statements."}
            </Text>
          )}
          <Text>{"Wav2Vec2 transcribed the audio. CLIP and Windows OCR examined " + review.frames + " frames. " + review.model + " compared one key frame per scene with its transcript."}</Text>
          <Text>MiniLM checked the layout and symbols against the wording. Flags guide human review. A matching transcript cannot prove that a diagram explains the claim.</Text>
        </CollapsibleContent>
      </Collapsible>
    </View>
  );
}
