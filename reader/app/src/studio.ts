import { postJson } from "./server";

export type Source = { id: string; edition: string };

/** Stüdyo uç noktaları. X-Strudy başlığı tarayıcıdan gelen sahte form gönderimlerini ayırt eder. */
export function request<T>(source: Source, action: string, details: object = {}) {
  return postJson<T>("/api/v1/studio/" + action, { ...source, ...details }, { "X-Strudy": "studio" });
}
