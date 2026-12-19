// Sunucu bağlantısı. Web derlemesi sunucunun kendisinden açılır (aynı köken, oturum çerezi).
// iOS ve Android sunucu adresini ve erişim belirtecini cihazda saklar ve her isteğe Authorization başlığı ekler.
import * as SecureStore from "expo-secure-store";
import * as React from "react";
import { Platform } from "react-native";
import * as store from "./store";

export type Health = { ok: boolean; mode: "local" | "published"; generation: boolean; auth: boolean; authorized: boolean; upload?: boolean;
  /** Dış uygulamalar MCP ile bağlanabilir (mcp: uç noktanın yolu). */
  remote?: boolean; mcp?: string };
type Connection = { url: string; token: string; mediaKey: string };
type State = Connection & {
  health?: Health;
  error?: string;
  ready: boolean;
  /** Kayıtlı sunucu adresleri, en son kullanılan önce. */
  servers: string[];
  connect: (url: string, token: string) => Promise<void>;
  forget: (url: string) => Promise<void>;
  refresh: () => void;
};

const web = Platform.OS === "web";
const envUrl = (process.env.EXPO_PUBLIC_STRUDY_API_URL ?? "").replace(/\/+$/, "");
const origin = web && typeof location !== "undefined" ? location.origin : "";

function defaultUrl() {
  return envUrl || origin;
}

/** Web uygulaması başka bir sunucuya bağlıysa çerez yerine başlık ve medya anahtarı kullanılır. */
const crossOrigin = (url: string) => web && !!url && url !== origin;

// Belirteç sunucu başına saklanır: mobilde güvenli depoda, web'de (yalnızca başka sunucular için) yerel depoda.
const secureKey = (url: string) => "strudy.token." + Array.from(url).reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7).toString(36);
type Saved = { token: string; mediaKey: string };
async function loadAuth(url: string): Promise<Saved> {
  if (web) return store.get<Record<string, Saved>>("strudy:auth", {})[url] ?? { token: "", mediaKey: "" };
  const raw = await SecureStore.getItemAsync(secureKey(url)).catch(() => null);
  return raw ? (JSON.parse(raw) as Saved) : { token: "", mediaKey: "" };
}
async function saveAuth(url: string, auth: Saved | null) {
  if (web) {
    const all = { ...store.get<Record<string, Saved>>("strudy:auth", {}) };
    if (auth && (auth.token || auth.mediaKey)) all[url] = auth;
    else delete all[url];
    store.set("strudy:auth", all);
    return;
  }
  if (auth?.token) await SecureStore.setItemAsync(secureKey(url), JSON.stringify(auth));
  else await SecureStore.deleteItemAsync(secureKey(url)).catch(() => {});
}

// Modül düzeyinde de tutulur: medya kaynakları ve fetch yardımcıları bağlama erişmeden kullanabilsin.
let current: Connection = { url: defaultUrl(), token: "", mediaKey: "" };

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function headers(extra?: Record<string, string>, connection = current): Record<string, string> {
  const bearer = connection.token && (!web || crossOrigin(connection.url));
  return { ...(bearer ? { Authorization: "Bearer " + connection.token } : {}), ...extra };
}

export function absolute(path: string, base = current.url) {
  if (/^https?:\/\//.test(path)) return path;
  return base + (path.startsWith("/") ? path : "/" + path);
}

/** Ses, video ve görüntü kaynağı. Web'de aynı sunucuda çerez, başka sunucuda medya anahtarı; mobilde başlık. */
export function media(path: string): { uri: string; headers?: Record<string, string> } {
  const uri = absolute(path);
  if (web) {
    const keyed = crossOrigin(current.url) && current.mediaKey && uri.startsWith(current.url + "/output/");
    return { uri: keyed ? uri + (uri.includes("?") ? "&" : "?") + "k=" + current.mediaKey : uri };
  }
  const h = headers();
  return Object.keys(h).length ? { uri, headers: h } : { uri };
}

async function parse<T>(response: Response): Promise<T> {
  const type = response.headers.get("content-type") ?? "";
  const body = type.includes("application/json") ? await response.json() : null;
  if (!response.ok) throw new HttpError(response.status, body?.error ?? (response.status === 401 ? "Erişim belirteci gerekli." : "Sunucuya ulaşılamadı."));
  if (body === null) throw new HttpError(response.status, "Sunucu beklenmeyen bir yanıt verdi.");
  return body as T;
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(absolute(path), { headers: headers(), credentials: "include", cache: "no-store" });
  return parse<T>(response);
}

export async function postJson<T>(path: string, body: object, extra?: Record<string, string>): Promise<T> {
  const response = await fetch(absolute(path), {
    method: "POST",
    credentials: "include",
    headers: headers({ "Content-Type": "application/json", ...extra }),
    body: JSON.stringify(body),
  });
  return parse<T>(response);
}

export type Uploaded = { name: string; size: number; unchanged: boolean; replaced: boolean; watching: boolean };

/** PDF'i yerel sunucunun sources/ klasörüne gönderir. Web'de File, mobilde dosya adresi verilir. */
export async function uploadPdf(file: { name: string; uri: string; file?: Blob }, replace = false): Promise<Uploaded> {
  const body = file.file ?? (await (await fetch(file.uri)).blob());
  const response = await fetch(absolute("/api/v1/sources" + (replace ? "?replace=1" : "")), {
    method: "POST",
    credentials: "include",
    headers: headers({ "Content-Type": "application/pdf", "X-Strudy": "upload", "X-Filename": encodeURIComponent(file.name) }),
    body,
  });
  return parse<Uploaded>(response);
}

export type Arxiv = Uploaded & { arxiv: string; title: string; authors: string[]; year: string; abs: string };

/** arXiv numarası veya bağlantısından makaleyi sunucuya indirtir. */
export function addArxiv(id: string, replace = false) {
  return postJson<Arxiv>("/api/v1/sources/arxiv", { id, replace }, { "X-Strudy": "upload" });
}

const Context = React.createContext<State | null>(null);

export function ServerProvider({ children }: { children: React.ReactNode }) {
  const [connection, setConnection] = React.useState<Connection>(current);
  const [servers, setServers] = React.useState<string[]>([]);
  const [health, setHealth] = React.useState<Health>();
  const [error, setError] = React.useState<string>();
  const [ready, setReady] = React.useState(false);
  const [revision, refresh] = React.useReducer((x: number) => x + 1, 0);

  React.useEffect(() => {
    (async () => {
      const url = store.get<string>("strudy:server", "") || defaultUrl();
      current = { url, ...(await loadAuth(url)) };
      setServers(store.get<string[]>("strudy:servers", []));
      setConnection(current);
      setReady(true);
    })();
  }, []);

  React.useEffect(() => {
    if (!ready) return;
    let alive = true;
    setError(undefined);
    if (!current.url) {
      setHealth(undefined);
      setError("Sunucu adresi girilmedi.");
      return;
    }
    getJson<Health>("/api/v1/health")
      .then((h) => alive && setHealth(h))
      .catch((e: Error) => alive && (setHealth(undefined), setError(e.message || "Sunucuya ulaşılamadı.")));
    return () => {
      alive = false;
    };
  }, [ready, connection, revision]);

  const remember = (url: string, list: string[]) => {
    const next = [url, ...list.filter((u) => u !== url)].filter((u) => u && u !== origin).slice(0, 12);
    store.set("strudy:servers", next);
    setServers(next);
  };

  const connect = React.useCallback(async (url: string, token: string) => {
    const clean = url.trim().replace(/\/+$/, "") || defaultUrl();
    if (!/^https?:\/\/[^\s/]+/.test(clean)) throw new Error("Adres http:// veya https:// ile başlamalı.");
    const saved = await loadAuth(clean);
    let next: Connection = { url: clean, token: token.trim() || saved.token, mediaKey: saved.mediaKey };
    // Önce sunucuya ulaşılıyor mu bakılır: yanlış adres kaydedilmez.
    const probe = await fetch(absolute("/api/v1/health", clean), { headers: headers(undefined, next), credentials: "include" })
      .then((r) => parse<Health>(r))
      .catch((e: Error) => {
        throw new Error(e instanceof HttpError ? e.message : crossOrigin(clean)
          ? "Sunucuya ulaşılamadı. Adresi ve sunucunun STRUDY_ALLOWED_ORIGINS ayarında " + origin + " bulunduğunu kontrol et."
          : "Sunucuya ulaşılamadı. Adresi kontrol et.");
      });
    if (probe.auth && next.token) {
      // Belirteç denenir; web'de oturum çerezi, başka sunucuda medya anahtarı alınır.
      const response = await fetch(absolute("/api/v1/session", clean), {
        method: "POST", credentials: "include",
        headers: headers({ "Content-Type": "application/json" }, next), body: JSON.stringify({ token: next.token }),
      });
      const session = await parse<{ ok: boolean; media?: string }>(response);
      next = { ...next, mediaKey: session.media ?? "" };
    }
    if (probe.auth && !next.token && !probe.authorized) throw new Error("Bu sunucu erişim belirteci istiyor.");
    // Aynı sunucuda web çerezi yeterlidir; belirteç yalnızca başka sunucular ve mobil için saklanır.
    await saveAuth(clean, web && !crossOrigin(clean) ? null : next);
    current = web && !crossOrigin(clean) ? { url: clean, token: "", mediaKey: "" } : next;
    store.set("strudy:server", clean === defaultUrl() ? "" : clean);
    remember(clean, store.get<string[]>("strudy:servers", []));
    setConnection(current);
  }, []);

  const forget = React.useCallback(async (url: string) => {
    await saveAuth(url, null);
    const next = store.get<string[]>("strudy:servers", []).filter((u) => u !== url);
    store.set("strudy:servers", next);
    setServers(next);
    if (url === current.url) {
      store.set("strudy:server", "");
      current = { url: defaultUrl(), ...(await loadAuth(defaultUrl())) };
      setConnection(current);
    }
  }, []);

  const value = React.useMemo(
    () => ({ ...connection, servers, health, error, ready, connect, forget, refresh }),
    [connection, servers, health, error, ready, connect, forget],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useServer() {
  const value = React.useContext(Context);
  if (!value) throw new Error("ServerProvider eksik");
  return value;
}

/** JSON uç noktasını yükler. poll verilirse belirli aralıklarla yeniler ve yalnızca değişince günceller. */
export function useJson<T>(path: string | null, poll = 0) {
  const { health, url, token } = useServer();
  const [data, setData] = React.useState<T>();
  const [error, setError] = React.useState<string>();
  const [revision, reload] = React.useReducer((x: number) => x + 1, 0);
  const usable = !!health && (!health.auth || health.authorized || (!web && !!token));
  React.useEffect(() => {
    if (!path || !usable) return;
    let alive = true;
    let snapshot = "";
    const load = () =>
      getJson<T>(path)
        .then((d) => {
          if (!alive) return;
          const signature = JSON.stringify(d);
          if (signature !== snapshot) {
            snapshot = signature;
            setData(d);
          }
          setError(undefined);
        })
        .catch((e: Error) => alive && setError(e.message));
    setData(undefined);
    load();
    const timer = poll ? setInterval(load, poll) : undefined;
    return () => {
      alive = false;
      if (timer) clearInterval(timer);
    };
  }, [path, poll, usable, url, token, revision]);
  return { data, error, reload, loading: !!path && usable && data === undefined && !error };
}
