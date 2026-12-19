// Dış uygulamalardan (MCP istemcileri) gelen komutlar: sunucudaki /api/v1/remote kuyruğu uzun beklemeyle dinlenir.
// Komutlar: sayfa açma, oynatma, A2UI yüzeyi gösterme. Uygulama durumunu ve yüzey olaylarını sunucuya bildirir.
import { A2uiSurface } from "@kit/a2ui/native";
import { router, useGlobalSearchParams, usePathname } from "expo-router";
import * as React from "react";
import { getJson, postJson, useServer } from "./server";
import * as store from "./store";
import { Sheet, useSurface } from "./ui";

export type Command =
  | { seq: number; at: number; type: "navigate"; path: string; params?: Record<string, string> }
  | { seq: number; at: number; type: "playback"; action: "play" | "pause" | "toggle" | "seek" | "rate"; t?: number; rate?: number }
  | { seq: number; at: number; type: "surface"; message?: { createSurface?: { surfaceId: string } }; close?: boolean }
  | { seq: number; at: number; type: "refresh" };
type Playback = Extract<Command, { type: "playback" }>;
export type PlayerState = { id?: string; title?: string; playing?: boolean; t?: number; duration?: number };

// Dinleme sayfası oynatma komutlarına abone olur ve oynatıcı durumunu bildirir.
const listeners = new Set<(c: Playback) => void>();
const changes = new Set<() => void>();
let player: PlayerState = {};
let last: Command | undefined;

export function onPlayback(fn: (c: Playback) => void) {
  listeners.add(fn);
  return () => void listeners.delete(fn);
}
export function reportPlayer(state: PlayerState) {
  player = state;
  changes.forEach((f) => f());
}
/** Son alınan komut (Dış uygulamalar sayfasında gösterilir). */
export function useLastCommand() {
  const [, tick] = React.useReducer((x: number) => x + 1, 0);
  React.useEffect(() => {
    changes.add(tick);
    return () => void changes.delete(tick);
  }, []);
  return last;
}
export const remoteAllowed = () => store.get<boolean>("strudy:remote", true);
export function setRemoteAllowed(on: boolean) {
  store.set("strudy:remote", on);
  changes.forEach((f) => f());
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function RemoteBridge() {
  const { health, url, token } = useServer();
  const pathname = usePathname();
  const params = useGlobalSearchParams();
  const [surface, setSurface] = React.useState<Extract<Command, { type: "surface" }>["message"]>();
  const [allowed, setAllowed] = React.useState(remoteAllowed());
  React.useEffect(() => {
    const f = () => setAllowed(remoteAllowed());
    changes.add(f);
    return () => void changes.delete(f);
  }, []);
  const enabled = !!health?.remote && (!health.auth || !!health.authorized || !!token) && allowed;

  const apply = React.useCallback((c: Command) => {
    last = c;
    changes.forEach((f) => f());
    if (c.type === "navigate") router.navigate({ pathname: c.path as never, params: c.params ?? {} });
    else if (c.type === "playback") listeners.forEach((f) => f(c));
    else if (c.type === "surface") setSurface(c.close ? undefined : c.message);
  }, []);

  React.useEffect(() => {
    if (!enabled) return;
    let alive = true;
    (async () => {
      // İlk istek yalnızca sırayı öğrenir: uygulama açılmadan önceki komutlar yeniden uygulanmaz.
      let seq = -1;
      while (alive) {
        try {
          const got = await getJson<{ seq: number; commands: Command[] }>(`/api/v1/remote?after=${Math.max(seq, 0)}&wait=${seq < 0 ? 0 : 25}`);
          if (!alive) break;
          if (seq >= 0) got.commands.forEach(apply);
          seq = got.seq;
        } catch {
          await wait(5000);
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, [enabled, url, apply]);

  // Uygulama durumu: sayfa değişince ve oynatıcı değişince (en çok 3 saniyede bir) bildirilir.
  const route = pathname + "?" + new URLSearchParams(params as Record<string, string>).toString();
  React.useEffect(() => {
    if (!enabled) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const send = () => {
      timer = undefined;
      postJson("/api/v1/remote/state", { route: pathname, params: params as Record<string, string>, player, surface: !!surface }, { "X-Strudy": "remote" }).catch(() => {});
    };
    const schedule = () => void (timer ??= setTimeout(send, 3000));
    send();
    changes.add(schedule);
    return () => {
      changes.delete(schedule);
      if (timer) clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, route, !!surface]);

  const id = surface?.createSurface?.surfaceId ?? "mcp";
  const processor = useSurface(surface ?? null, (name, context) => {
    postJson("/api/v1/remote/event", { name, surface: id, context }, { "X-Strudy": "remote" }).catch(() => {});
    setSurface(undefined);
  }, "tr-TR", [surface]);
  return (
    <Sheet open={!!surface && !!processor} onClose={() => setSurface(undefined)} title="Dış uygulamadan" description="Bir MCP istemcisi bu kartı gönderdi.">
      {processor ? <A2uiSurface processor={processor} surfaceId={id} /> : null}
    </Sheet>
  );
}
