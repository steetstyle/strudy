// Kalıcı anahtar-değer deposu. Açılışta bir kez AsyncStorage'dan belleğe okunur, sonra eşzamanlı okunur.
// Web'de AsyncStorage localStorage kullanır. Anahtarlar eski oynatıcıyla aynıdır (strudy:saved, listen:pos:…),
// böylece aynı tarayıcıdaki eski dinleme konumları ve yer imleri korunur.
import AsyncStorage from "@react-native-async-storage/async-storage";

const memory = new Map<string, string>();
const listeners = new Set<() => void>();
let loaded: Promise<void> | null = null;

export function hydrate(): Promise<void> {
  loaded ??= (async () => {
    try {
      const keys = await AsyncStorage.getAllKeys();
      for (const [k, v] of await AsyncStorage.multiGet(keys)) if (v !== null) memory.set(k, v);
    } catch {
      // Depo kullanılamıyorsa (özel tarama) değerler yalnızca bu oturumda tutulur.
    }
  })();
  return loaded;
}

export function get<T>(key: string, fallback: T): T {
  const raw = memory.get(key);
  if (raw === undefined) return fallback;
  try {
    return (JSON.parse(raw) as T) ?? fallback;
  } catch {
    return fallback;
  }
}

export function set(key: string, value: unknown) {
  const raw = JSON.stringify(value);
  memory.set(key, raw);
  AsyncStorage.setItem(key, raw).catch(() => {});
  listeners.forEach((l) => l());
}

export function remove(key: string) {
  memory.delete(key);
  AsyncStorage.removeItem(key).catch(() => {});
  listeners.forEach((l) => l());
}

export function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
