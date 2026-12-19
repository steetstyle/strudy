// Sunucu bağlantısı. Web derlemesi sunucunun kendisinden açılır (aynı köken, oturum çerezi).
// iOS ve Android sunucu adresini ve erişim belirtecini cihazda saklar ve her isteğe Authorization başlığı ekler.
import * as SecureStore from "expo-secure-store";
import * as React from "react";
import { Platform } from "react-native";
import * as store from "./store";

export type Health = { ok: boolean; mode: "local" | "published"; generation: boolean; auth: boolean; authorized: boolean };
type Connection = { url: string; token: string };
type State = Connection & {
  health?: Health;
  error?: string;
  ready: boolean;
  connect: (url: string, token: string) => Promise<void>;
  refresh: () => void;
};

const web = Platform.OS === "web";
const TOKEN_KEY = "strudy.token";
const envUrl = (process.env.EXPO_PUBLIC_STRUDY_API_URL ?? "").replace(/\/+$/, "");

function defaultUrl() {
  if (envUrl) return envUrl;
  if (web && typeof location !== "undefined") return location.origin;
  return "";
}

// Modül düzeyinde de tutulur: medya kaynakları ve fetch yardımcıları bağlama erişmeden kullanabilsin.
let current: Connection = { url: defaultUrl(), token: "" };

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function headers(extra?: Record<string, string>): Record<string, string> {
  return { ...(current.token && !web ? { Authorization: "Bearer " + current.token } : {}), ...extra };
}

export function absolute(path: string) {
  if (/^https?:\/\//.test(path)) return path;
  return current.url + (path.startsWith("/") ? path : "/" + path);
}

/** Ses, video ve görüntü kaynağı. Web'de çerez kullanılır, native'de başlık eklenir. */
export function media(path: string): { uri: string; headers?: Record<string, string> } {
  const h = headers();
  return Object.keys(h).length ? { uri: absolute(path), headers: h } : { uri: absolute(path) };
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

const Context = React.createContext<State | null>(null);

export function ServerProvider({ children }: { children: React.ReactNode }) {
  const [connection, setConnection] = React.useState<Connection>(current);
  const [health, setHealth] = React.useState<Health>();
  const [error, setError] = React.useState<string>();
  const [ready, setReady] = React.useState(false);
  const [revision, refresh] = React.useReducer((x: number) => x + 1, 0);

  React.useEffect(() => {
    (async () => {
      const saved = store.get<string>("strudy:server", "");
      let token = "";
      if (!web) token = (await SecureStore.getItemAsync(TOKEN_KEY).catch(() => null)) ?? "";
      current = { url: saved || defaultUrl(), token };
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

  const connect = React.useCallback(async (url: string, token: string) => {
    const clean = url.trim().replace(/\/+$/, "");
    if (clean && !/^https?:\/\/[^\s/]+/.test(clean)) throw new Error("Adres http:// veya https:// ile başlamalı.");
    current = { url: clean || defaultUrl(), token: web ? "" : token.trim() };
    if (web && token.trim()) await postJson("/api/v1/session", { token: token.trim() });
    if (!web) {
      if (token.trim()) await SecureStore.setItemAsync(TOKEN_KEY, token.trim());
      else await SecureStore.deleteItemAsync(TOKEN_KEY).catch(() => {});
    }
    store.set("strudy:server", clean === defaultUrl() ? "" : clean);
    setConnection(current);
  }, []);

  const value = React.useMemo(() => ({ ...connection, health, error, ready, connect, refresh }), [connection, health, error, ready, connect]);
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
