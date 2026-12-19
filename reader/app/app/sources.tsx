// Kaynaklarım: PDF ekleme ve sources/ klasöründeki her PDF'in üretim hattındaki durumu (adım, model, süre).
// Yalnızca yerel modda, bu bilgisayardan.
import { Badge, Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Icon, Progress, Spinner, Text } from "@kit/ui-native";
import { router } from "expo-router";
import { Check, ChevronDown, Circle, Cpu, Headphones, RotateCcw, X } from "lucide-react-native";
import * as React from "react";
import { ScrollView, View } from "react-native";
import { duration } from "../src/format";
import { postJson, useJson, useServer } from "../src/server";
import { BottomTabs, PageTabs } from "../src/tabs";
import { AppBar, Notice, Wrap } from "../src/ui";
import { AddPdf } from "../src/upload";

type State = "queued" | "processing" | "retrying" | "failed" | "ready";
type Source = {
  name: string; size: number; added: number; id: string; record: boolean; state: State;
  step?: string; index?: number; total?: number; at?: number; since?: number; attempts?: number; detail?: string;
  model?: string; device?: string; plan?: string[]; history?: Step[]; finished?: number;
};
type Step = { step: string; model: string; start: number; end: number | null };
type Listing = { watching: boolean; phase?: string; detail?: string; files: Source[] };

const LABEL: Record<State, [string, "neutral" | "brand" | "positive" | "warning" | "negative"]> = {
  queued: ["Sırada", "neutral"],
  processing: ["İşleniyor", "brand"],
  retrying: ["Tekrar denenecek", "warning"],
  failed: ["Başarısız", "negative"],
  ready: ["Hazır", "positive"],
};
const ORDER: State[] = ["processing", "retrying", "failed", "queued", "ready"];

const megabytes = (n: number) =>
  n < 2 ** 20 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 2 ** 20).toLocaleString("tr-TR", { maximumFractionDigits: 1 }) + " MB";
const since = (t?: number) => (t ? duration(Math.max(0, Date.now() / 1000 - t)) : "");

const length = (a: number, b?: number | null) => duration(Math.max(1, (b ?? Date.now() / 1000) - a));

/** Adım çizelgesi: biten adımlar süresiyle, süren adım modeliyle, bekleyenler soluk. */
function Timeline({ item }: { item: Source }) {
  const history = item.history ?? [];
  const plan = item.plan ?? history.map((h) => h.step);
  const done = new Map(history.map((h) => [h.step, h]));
  const last = history.at(-1);
  const broken = item.state === "failed" || item.state === "retrying";
  const finished = item.state === "ready";
  return (
    <View role="list" aria-label="Üretim adımları" className="gap-0">
      {plan.map((name, i) => {
        const h = done.get(name);
        const running = item.state === "processing" && h && h === last;
        const failed = broken && h && h === last;
        const skipped = !h && (finished || broken && last && plan.indexOf(last.step) > i);
        const tone = failed ? "bg-negative-subtle" : running ? "bg-brand-subtle" : h ? "bg-positive-subtle" : "bg-neutral-subtle";
        const icon = failed ? X : h && !running ? Check : Circle;
        const state = failed ? "başarısız" : running ? "sürüyor" : h ? "bitti" : skipped ? "gerekmedi" : "bekliyor";
        return (
          <View key={name} role="listitem" aria-label={`${i + 1}. ${name}: ${state}`} className="flex-row gap-3">
            <View className="items-center">
              <View className={"h-6 w-6 items-center justify-center rounded-full " + tone}>
                {running ? <Spinner size="small" /> : <Icon as={icon} size={14} />}
              </View>
              {i < plan.length - 1 && <View className="w-px flex-1 bg-neutral-mark" />}
            </View>
            <View className={"flex-1 gap-0.5 pb-3" + (!h ? " opacity-60" : "")}>
              <View className="flex-row flex-wrap items-center gap-2">
                <Text className={running || failed ? "font-semibold" : undefined}>{name}</Text>
                {h && <Text variant="caption">{running ? length(h.start) + " sürüyor" : failed ? "burada durdu" : length(h.start, h.end)}</Text>}
                {skipped && <Text variant="caption">gerekmedi</Text>}
              </View>
              {h?.model ? (
                <View className="flex-row">
                  <Badge tone={running ? "brand" : failed ? "negative" : "neutral"}><Icon as={Cpu} size={12} /><Text>{h.model}</Text></Badge>
                </View>
              ) : null}
            </View>
          </View>
        );
      })}
    </View>
  );
}

function Row({ item, watching, retry }: { item: Source; watching: boolean; retry: (name: string) => Promise<void> }) {
  const [label, tone] = LABEL[item.state];
  const [busy, setBusy] = React.useState(false);
  // Süren ve hata veren işin adımları açık gelir, biten iş kapalı.
  const [open, setOpen] = React.useState(item.state !== "ready");
  const first = item.history?.[0]?.start;
  const end = item.history?.at(-1)?.end ?? item.finished;
  const total = first && end && item.state !== "processing" ? "toplam " + length(first, end) : "";
  return (
    <View role="listitem" className="gap-2 rounded-lg border border-line bg-surface-1 p-4">
      <View className="flex-row flex-wrap items-center gap-2">
        <Text className="flex-1 font-semibold" numberOfLines={2}>{item.name}</Text>
        <Badge tone={tone}><Text>{label}</Text></Badge>
      </View>
      <Text variant="caption">{megabytes(item.size) + " · eklendi " + since(item.added) + " önce"}</Text>
      {item.state === "processing" && (
        <View className="gap-2 rounded-md bg-brand-subtle p-3">
          <View className="flex-row flex-wrap items-center gap-2">
            <Spinner size="small" />
            <Text className="font-semibold">{item.step ? `Adım ${item.index}/${item.total} · ${item.step}` : "Hazırlanıyor"}</Text>
            {item.at ? <Text variant="caption">{since(item.at)}</Text> : null}
          </View>
          {item.model ? (
            <View className="flex-row flex-wrap items-center gap-2">
              <Badge tone="brand"><Icon as={Cpu} size={12} /><Text>{item.model}</Text></Badge>
              {item.device && <Badge tone="neutral"><Text>{item.device}</Text></Badge>}
            </View>
          ) : null}
          {item.index && item.total ? <Progress value={(item.index / item.total) * 100} aria-label={`Adım ${item.index} / ${item.total}`} /> : null}
          {item.since ? <Text variant="caption">{"Toplam " + since(item.since)}</Text> : null}
        </View>
      )}
      {item.state === "queued" && !watching && <Text variant="caption">İzleyici kapalı. scripts/strudy.cmd ile açınca işlenir.</Text>}
      {(item.state === "failed" || item.state === "retrying") && item.detail ? (
        <Notice tone={item.state === "failed" ? "negative" : "warning"}>{`Deneme ${item.attempts}/3 · ${item.detail}`}</Notice>
      ) : null}
      {(item.plan || item.history) && (
        <Collapsible open={open} onOpenChange={setOpen}>
          <CollapsibleTrigger asChild>
            <Button variant="ghost" size="sm" className="self-start" aria-expanded={open}>
              <Icon as={ChevronDown} className={open ? "rotate-180" : undefined} />
              <Text>{open ? "Adımları gizle" : `Adımlar${item.history?.length ? ` (${item.history.length}/${(item.plan ?? []).length || item.history.length})` : ""}${total ? " · " + total : ""}`}</Text>
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent className="pt-2">
            <Timeline item={item} />
          </CollapsibleContent>
        </Collapsible>
      )}
      <View className="flex-row flex-wrap gap-2">
        {item.record && (
          <Button variant="secondary" size="sm" onPress={() => router.push({ pathname: "/listen", params: { id: item.id } })}>
            <Icon as={Headphones} /><Text>{item.state === "ready" ? "Dinle" : "Önceki sürümü dinle"}</Text>
          </Button>
        )}
        {item.state === "failed" && (
          <Button variant="outline" size="sm" disabled={busy} onPress={async () => { setBusy(true); try { await retry(item.name); } finally { setBusy(false); } }}>
            <Icon as={RotateCcw} /><Text>Tekrar dene</Text>
          </Button>
        )}
      </View>
    </View>
  );
}

export default function SourcesScreen() {
  const { health } = useServer();
  const { data, error, reload } = useJson<Listing>(health?.upload ? "/api/v1/sources" : null, 4000);
  const [notice, setNotice] = React.useState<string>();
  const retry = React.useCallback(async (name: string) => {
    try {
      await postJson("/api/v1/sources/retry", { name }, { "X-Strudy": "upload" });
      setNotice(`${name} yeniden sıraya alındı.`);
      reload();
    } catch (e) {
      setNotice((e as Error).message);
    }
  }, [reload]);
  const files = React.useMemo(() => [...(data?.files ?? [])].sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state)), [data]);
  // Geçen süreler veri değişmese de güncel kalsın.
  const [, tick] = React.useReducer((x: number) => x + 1, 0);
  React.useEffect(() => {
    const timer = setInterval(tick, 10000);
    return () => clearInterval(timer);
  }, []);
  const counts = ORDER.map((s) => [s, files.filter((f) => f.state === s).length] as const).filter(([, n]) => n);

  return (
    <View className="flex-1 bg-surface-2">
      <AppBar />
      <ScrollView contentContainerClassName="pb-8">
        <Wrap className="gap-4 pt-4">
          <PageTabs current="sources" />
          <Text role="heading" aria-level={1} variant="h1">Kaynaklarım</Text>
          {!health?.upload ? (
            <Notice tone="warning">Kaynak ekleme ve işlem durumu yalnızca Strudy'nin çalıştığı bilgisayarda açılır.</Notice>
          ) : (
            <>
              <Text>
                Bilgisayarından PDF seç ya da arXiv numarasını (ör. 1706.03762) veya bağlantısını yaz. Eklenenler sırayla
                işlenir: özet, seslendirme, video ve denetim. Durumlarını bu sayfadan takip edebilirsin.
              </Text>
              <AddPdf onDone={reload} />
              <Text role="heading" aria-level={2} variant="h3">İşlem durumu</Text>
              {data && (
                <Notice tone={data.watching ? "neutral" : "warning"}>
                  {data.watching
                    ? "Yeni PDF izleyicisi açık. Eklenen dosyalar sırayla işlenir, bu sayfa kendiliğinden yenilenir."
                    : "Yeni PDF izleyicisi kapalı. İşlemek için scripts/strudy.cmd'yi çalıştır."}
                </Notice>
              )}
              {counts.length > 0 && <Text variant="caption">{counts.map(([s, n]) => `${n} ${LABEL[s][0].toLocaleLowerCase("tr-TR")}`).join(" · ")}</Text>}
              {notice && <Notice>{notice}</Notice>}
              {error && <Notice tone="negative">{"Durum alınamadı. " + error}</Notice>}
              {!data && !error && <View role="status" className="flex-row items-center gap-2"><Spinner /><Text>Yükleniyor…</Text></View>}
              {data && files.length === 0 && <Text>Henüz PDF eklenmedi.</Text>}
              <View role="list" className="gap-3">
                {files.map((f) => <Row key={f.name} item={f} watching={!!data?.watching} retry={retry} />)}
              </View>
            </>
          )}
        </Wrap>
      </ScrollView>
      <BottomTabs current="sources" />
    </View>
  );
}
