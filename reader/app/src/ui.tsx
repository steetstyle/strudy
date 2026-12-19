// Ekranların paylaştığı küçük bileşenler. Hepsi Kit (@kit/ui-native) bileşenleri ve belirteç sınıflarıyla çizilir.
import { MessageProcessor } from "@kit/a2ui/native";
import {
  Button, Drawer, DrawerContent, DrawerDescription, DrawerHeader, DrawerTitle, Icon, Select, SelectContent, SelectItem,
  SelectTrigger, SelectValue, Text, useTheme,
} from "@kit/ui-native";
import { router, type Href } from "expo-router";
import { ArrowLeft, Moon, Sun } from "lucide-react-native";
import * as React from "react";
import { Linking, Platform, Pressable, ScrollView, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Circle, Ellipse, G, Path, Rect } from "react-native-svg";
import tokens from "./illustration.tokens.json";
import { absolute } from "./server";

export function Brand({ size = 26 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 40 40" aria-hidden>
      <Rect width={40} height={40} rx={13} fill={tokens.mark.plate} />
      <G strokeLinecap="round" stroke={tokens.mark.stroke} fill="none" strokeWidth={2.9}>
        <Path d="M7.5 14v11l5 1.4 3.2 1.5M32.5 14v11l-5 1.4-3.2 1.5M13.7 11v10M26.3 11v10" />
        <Path d="M20 14v16" stroke={tokens.mark.spine} />
      </G>
    </Svg>
  );
}

export function back(fallback: Href = "/") {
  if (router.canGoBack()) router.back();
  else router.replace(fallback);
}

/** Üst çubuk: marka, isteğe bağlı geri düğmesi ve sağda eylemler. */
export function AppBar({ title, backTo, children }: { title?: string; backTo?: Href | false; children?: React.ReactNode }) {
  const inset = useSafeAreaInsets();
  return (
    <View role="banner" className="border-b border-line bg-surface-1" style={{ paddingTop: inset.top }}>
      <View className="mx-auto w-full max-w-5xl flex-row items-center gap-2 px-4 py-2">
        {backTo !== false && backTo !== undefined && (
          <Button variant="ghost" size="icon" aria-label="Geri" onPress={() => back(backTo)}>
            <Icon as={ArrowLeft} />
          </Button>
        )}
        <Pressable role="link" aria-label="Strudy kütüphanesi" onPress={() => router.navigate("/")} className="flex-row items-center gap-2 py-1">
          <Brand />
          <Text className="text-heading-sm font-semibold">Strudy</Text>
        </Pressable>
        {title ? <Text numberOfLines={1} className="ml-1 flex-1 text-on-surface-subtle">{title}</Text> : <View className="flex-1" />}
        {children}
      </View>
    </View>
  );
}

export function ThemeToggle() {
  const { resolvedMode, setMode } = useTheme();
  const dark = resolvedMode === "dark";
  return (
    <Button variant="ghost" size="icon" aria-label={dark ? "Açık tema" : "Koyu tema"} onPress={() => setMode(dark ? "light" : "dark")}>
      <Icon as={dark ? Sun : Moon} />
    </Button>
  );
}

/** Alt sayfa (Kit Drawer). Uzun içerik kaydırılır. */
export function Sheet({ open, onClose, title, description, children, side = "bottom" }: {
  open: boolean; onClose: () => void; title: string; description?: string; children: React.ReactNode; side?: "bottom" | "right" | "left";
}) {
  const { height } = useWindowDimensions();
  return (
    <Drawer open={open} onOpenChange={(v) => !v && onClose()} direction={side}>
      <DrawerContent>
        <DrawerHeader>
          <DrawerTitle>{title}</DrawerTitle>
          {description ? <DrawerDescription>{description}</DrawerDescription> : null}
        </DrawerHeader>
        <ScrollView style={{ maxHeight: height * 0.75 }} contentContainerClassName="gap-3 px-inset-card pb-8" keyboardShouldPersistTaps="handled">
          {children}
        </ScrollView>
      </DrawerContent>
    </Drawer>
  );
}

export type Option = { value: string; label: string };

/** Kit Select ile tek seçim. */
export function Picker({ value, options, onChange, label, placeholder, disabled, className }: {
  value: string; options: Option[]; onChange: (value: string) => void; label: string; placeholder?: string; disabled?: boolean; className?: string;
}) {
  const selected = options.find((o) => o.value === value);
  return (
    <Select value={selected ? { value: selected.value, label: selected.label } : undefined} onValueChange={(o) => o && onChange(o.value)} disabled={disabled}>
      <SelectTrigger aria-label={label} className={className}>
        <SelectValue placeholder={placeholder ?? label} />
      </SelectTrigger>
      <SelectContent>
        <ScrollView className="max-h-80">
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value} label={o.label} />
          ))}
        </ScrollView>
      </SelectContent>
    </Select>
  );
}

/** Sekme benzeri basılı düğmeler (aria-pressed). */
export function Segments<T extends string>({ value, options, onChange, label }: { value: T; options: readonly (readonly [T, string])[]; onChange: (v: T) => void; label: string }) {
  return (
    <View role="group" aria-label={label} className="flex-row flex-wrap gap-2">
      {options.map(([id, text]) => (
        <Button key={id} size="sm" variant={value === id ? "primary" : "secondary"} aria-pressed={value === id} onPress={() => onChange(id)}>
          <Text>{text}</Text>
        </Button>
      ))}
    </View>
  );
}

export function Notice({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "negative" | "warning" }) {
  const color = tone === "negative" ? "bg-negative-subtle" : tone === "warning" ? "bg-warning-subtle" : "bg-neutral-subtle";
  return (
    <View role={tone === "neutral" ? "status" : "alert"} className={"rounded-md px-3 py-2 " + color}>
      <Text>{children}</Text>
    </View>
  );
}

/** Dış bağlantı veya indirme: web'de yeni sekme, native'de sistem tarayıcısı. */
export function openExternal(path: string, download?: string) {
  const url = absolute(path);
  if (Platform.OS === "web") {
    const a = document.createElement("a");
    a.href = url;
    if (download !== undefined) a.download = download;
    else a.target = "_blank";
    a.rel = "noopener";
    a.click();
  } else Linking.openURL(url);
}

/** A2UI yüzeyi: mesaj işlenir, olaylar her zaman güncel geri çağrıya gider. */
export function useSurface(message: object | null, onEvent: (name: string, context: Record<string, unknown>, processor: MessageProcessor) => void, locale = "tr-TR", deps: unknown[] = []) {
  const handler = React.useRef(onEvent);
  handler.current = onEvent;
  return React.useMemo(() => {
    if (!message) return null;
    const engine: MessageProcessor = new MessageProcessor({
      locale,
      onMessage: (m) => {
        if ("error" in m) {
          console.error(m.error);
          return;
        }
        if ("action" in m) handler.current(m.action.name, (m.action.context ?? {}) as Record<string, unknown>, engine);
      },
    });
    engine.process(message as never);
    return engine;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}

/** Yayında olmayan kayıtlar için yayın kitaplarından türemeyen basit baskı motifleri (eski kapak çizimi). */
export function Cover({ index, book, size = 64 }: { index: number; book: boolean; size?: number }) {
  const [bg, fg, accent] = tokens.prints[index % tokens.prints.length];
  const repeat = (n: number) => Array.from({ length: n }, (_, i) => i);
  const motifs = [
    () => repeat(21).map((i) => <Ellipse key={i} cx={38} cy={47} rx={14} ry={39} transform={`rotate(${i * 8} 38 47)`} />),
    () => repeat(14).map((i) => <Path key={i} d={`M${-4 + i * 6} 0v27q0 14 -13 22t-13 25v22`} />),
    () => repeat(14).map((i) => <Ellipse key={i} cx={37} cy={15 + i * 5} rx={10 + Math.sin((i / 14) * Math.PI) * 22} ry={11} />),
    () => repeat(21).map((i) => <Path key={i} d={`M-5 ${i * 4}Q34 ${4 + i * 7} 48 ${37 + i * 2}T82 ${i * 5}`} />),
    () => repeat(12).map((i) => <Rect key={i} x={i * 2} y={11 + i * 2} width={77 - i * 4} height={77 - i * 4} transform={`rotate(${i * 7} 38 48)`} />),
    () => repeat(13).map((i) => <Circle key={i} cx={18 + i * 2.8} cy={40 + i} r={12 + i * 2} />),
  ];
  return (
    <View aria-hidden className="overflow-hidden rounded-sm" style={{ width: size, height: (size * 96) / 76 }}>
      <Svg width="100%" height="100%" viewBox="0 0 76 96">
        <Rect width={76} height={96} fill={bg} />
        <G stroke={fg} fill="none" strokeWidth={0.95}>
          {book ? repeat(14).map((i) => <Path key={i} d={`M-10 ${35 + i * 4}Q23 ${-6 + i * 4} 41 ${32 + i * 4}T98 ${22 + i * 4}`} />) : motifs[index % 6]()}
        </G>
        <Circle cx={book ? 53 : 38} cy={book ? 22 : 48} r={book ? 10 : 6} fill={accent} />
        <Path fill={tokens.spine} opacity={0.12} d="M0 0h5v96H0z" />
        <Path stroke={tokens.shine} opacity={0.18} d="M6 0v96" />
      </Svg>
    </View>
  );
}

/** Ekran içeriğini ortalar ve genişliği sınırlar. */
export function Wrap({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <View className={"mx-auto w-full max-w-5xl px-4 " + className}>{children}</View>;
}
