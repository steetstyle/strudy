export function duration(n = 0) {
  const minutes = Math.max(1, Math.floor(n / 60));
  return n < 60 ? Math.ceil(n) + " sn" : (minutes >= 60 ? Math.floor(minutes / 60) + " sa " : "") + (minutes % 60 ? (minutes % 60) + " dk" : "");
}

/** 0:00 veya 1:02:03 */
export function clock(value: number) {
  const v = Math.max(0, value || 0);
  return (v >= 3600 ? Math.floor(v / 3600) + ":" : "") + String(Math.floor(v / 60) % 60).padStart(v >= 3600 ? 2 : 1, "0") + ":" + String(Math.floor(v % 60)).padStart(2, "0");
}

/** "Başlık (Yazar, 2020)" -> ["Başlık", "Yazar · 2020"] */
export function parts(title: string): [string, string] {
  const match = title.match(/^(.*) \((.+), (\d{4})\)$/);
  return match ? [match[1], match[2] + " · " + match[3]] : [title, ""];
}

export const fold = (t: string) => t.toLocaleLowerCase("tr-TR").normalize("NFD").replace(/\p{M}/gu, "").replaceAll("ı", "i");

/** Başlangıç zamanına göre sıralı öğelerde t anındaki öğe (reader/player/collection.js ile aynı). */
export function locate<T extends { s: number; cue?: number }>(items: T[], t: number) {
  let low = 0;
  let high = items.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if ((items[mid].cue ?? items[mid].s) <= t + 0.002) low = mid + 1;
    else high = mid;
  }
  return Math.max(0, low - 1);
}

export const number = (n: number) => n.toLocaleString("tr-TR");
