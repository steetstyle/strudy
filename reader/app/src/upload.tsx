// Kütüphaneye PDF ekleme: dosyadan veya arXiv numarasından. Dosya yerel sunucunun sources/ klasörüne yazılır,
// yeni PDF izleyicisi kendiliğinden işler.
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, Button, Icon, Input, Spinner, Text,
} from "@kit/ui-native";
import * as DocumentPicker from "expo-document-picker";
import { Download, FilePlus } from "lucide-react-native";
import * as React from "react";
import { View } from "react-native";
import { addArxiv, HttpError, uploadPdf, useServer, type Uploaded } from "./server";
import { Notice, openExternal } from "./ui";

type Picked = { name: string; uri: string; file?: Blob };
type Job = { kind: "file"; file: Picked; label: string } | { kind: "arxiv"; id: string; label: string };
type Result = { tone: "neutral" | "negative" | "warning"; text: string; link?: string };

function message(done: Uploaded & { title?: string; abs?: string }): Result {
  const name = done.title ?? done.name;
  if (done.unchanged) return { tone: "neutral", text: `${name} zaten kütüphanede.` };
  const what = done.replaced ? `${name} güncellendi.` : `${name} eklendi.`;
  const link = done.abs;
  return done.watching
    ? { tone: "neutral", text: `${what} İşlenmesi birkaç dakika sürer. Hazır olunca kütüphanede görünür.`, link }
    : { tone: "warning", text: `${what} İşlemek için scripts/strudy.cmd ile yeni PDF izlemeyi aç.`, link };
}

/** Yalnızca sunucu bu istemciden eklemeye izin veriyorsa görünür (yerel mod, bu bilgisayar). */
export function AddPdf({ onDone }: { onDone?: () => void }) {
  const { health } = useServer();
  const [busy, setBusy] = React.useState(false);
  const [arxiv, setArxiv] = React.useState("");
  const [results, setResults] = React.useState<Result[]>([]);
  const [conflict, setConflict] = React.useState<{ job: Job; rest: Job[] }>();

  const run = React.useCallback(async (jobs: Job[], replace = false) => {
    setBusy(true);
    try {
      for (let i = 0; i < jobs.length; i++) {
        const job = jobs[i];
        try {
          const force = replace && i === 0;
          const done = job.kind === "file" ? await uploadPdf(job.file, force) : await addArxiv(job.id, force);
          setResults((r) => [...r, message(done)]);
          if (job.kind === "arxiv") setArxiv("");
        } catch (e) {
          if (e instanceof HttpError && e.status === 409) {
            setConflict({ job, rest: jobs.slice(i + 1) });
            return;
          }
          setResults((r) => [...r, { tone: "negative", text: `${job.label}: ${(e as Error).message || "Eklenemedi."}` }]);
        }
      }
      onDone?.();
    } finally {
      setBusy(false);
    }
  }, [onDone]);

  const pick = React.useCallback(async () => {
    const picked = await DocumentPicker.getDocumentAsync({ type: "application/pdf", multiple: true, copyToCacheDirectory: true });
    if (picked.canceled || !picked.assets?.length) return;
    setResults([]);
    await run(picked.assets.map((a) => ({ kind: "file", file: { name: a.name, uri: a.uri, file: a.file }, label: a.name })));
  }, [run]);

  const fetchArxiv = React.useCallback(() => {
    const id = arxiv.trim();
    if (!id || busy) return;
    setResults([]);
    void run([{ kind: "arxiv", id, label: "arXiv " + id }]);
  }, [arxiv, busy, run]);

  if (!health?.upload) return null;
  return (
    <View className="gap-2">
      <View className="flex-row flex-wrap items-center gap-2">
        <Button variant="outline" onPress={pick} disabled={busy} aria-label="Bilgisayardan PDF ekle">
          {busy ? <Spinner /> : <Icon as={FilePlus} />}
          <Text>{busy ? "Ekleniyor…" : "PDF ekle"}</Text>
        </Button>
        <View className="min-w-64 flex-1 flex-row items-center gap-2">
          <Input
            className="flex-1"
            aria-label="arXiv numarası veya bağlantısı"
            placeholder="arXiv numarası, ör. 1706.03762"
            value={arxiv}
            onChangeText={setArxiv}
            onSubmitEditing={fetchArxiv}
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="go"
            editable={!busy}
          />
          <Button variant="secondary" onPress={fetchArxiv} disabled={busy || !arxiv.trim()} aria-label="arXiv'den indir">
            <Icon as={Download} />
            <Text>arXiv'den indir</Text>
          </Button>
        </View>
      </View>
      {results.map((r, i) => (
        <View key={i} className="gap-1">
          <Notice tone={r.tone}>{r.text}</Notice>
          {r.link ? (
            <Button variant="link" size="sm" className="self-start" onPress={() => openExternal(r.link!)}>
              <Text>arXiv sayfası ve makalenin lisansı</Text>
            </Button>
          ) : null}
        </View>
      ))}
      <AlertDialog open={!!conflict} onOpenChange={(open) => !open && setConflict(undefined)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Aynı adla bir PDF var</AlertDialogTitle>
            <AlertDialogDescription>
              {conflict?.job.label} kütüphanede farklı bir içerikle duruyor. Yenisiyle değiştirilirse kayıt yeniden üretilir, önceki çıktılar output/.previous altında saklanır.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onPress={() => { const c = conflict; setConflict(undefined); if (c?.rest.length) void run(c.rest); }}>
              <Text>Atla</Text>
            </AlertDialogCancel>
            <AlertDialogAction onPress={() => { const c = conflict; setConflict(undefined); if (c) void run([c.job, ...c.rest], true); }}>
              <Text>Değiştir</Text>
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </View>
  );
}
