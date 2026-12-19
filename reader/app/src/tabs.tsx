import { Button, Icon, Text } from "@kit/ui-native";
import { router } from "expo-router";
import { Bookmark, FolderInput, History, LibraryBig } from "lucide-react-native";
import * as React from "react";
import { Pressable, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useServer } from "./server";

export type Page = "all" | "recent" | "saved" | "sources";
const PAGES = [["all", "Kütüphane", LibraryBig], ["recent", "Geçmiş", History], ["saved", "Kaydedilenler", Bookmark]] as const;

/** Dar ekranda (telefon) sekmeler altta sabit çubukta, geniş ekranda üst menüde durur. */
export const useNarrow = () => useWindowDimensions().width < 768;

function useTabs(current: Page) {
  const { health } = useServer();
  const go = (key: Page) => {
    if (key === current) return;
    if (key === "sources") router.navigate("/sources");
    else if (current === "sources") router.navigate({ pathname: "/", params: { tab: key } });
    else router.setParams({ tab: key });
  };
  const tabs: (readonly [Page, string, typeof LibraryBig])[] = [...PAGES, ...(health?.upload ? [["sources", "Kaynaklarım", FolderInput] as const] : [])];
  return { tabs, go };
}

/** Üst menü (geniş ekran): kütüphane sekmeleri ve (yerel modda) Kaynaklarım. */
export function PageTabs({ current }: { current: Page }) {
  const { tabs, go } = useTabs(current);
  if (useNarrow()) return null;
  return (
    <View role="navigation" aria-label="Kütüphane menüsü" className="flex-row flex-wrap gap-1">
      {tabs.map(([key, label, IconType]) => (
        <Button key={key} variant={current === key ? "secondary" : "ghost"} size="sm" aria-current={current === key ? "page" : undefined} onPress={() => go(key)}>
          <Icon as={IconType} />
          <Text>{label}</Text>
        </Button>
      ))}
    </View>
  );
}

/** Alt sekme çubuğu (dar ekran): ekranın altında sabit, başparmakla erişilir. */
export function BottomTabs({ current }: { current: Page }) {
  const { tabs, go } = useTabs(current);
  const inset = useSafeAreaInsets();
  if (!useNarrow()) return null;
  return (
    <View role="navigation" aria-label="Kütüphane menüsü" className="flex-row border-t border-line bg-surface-1" style={{ paddingBottom: inset.bottom }}>
      {tabs.map(([key, label, IconType]) => {
        const active = current === key;
        return (
          <Pressable key={key} role="tab" aria-selected={active} aria-label={label} onPress={() => go(key)}
            className="min-h-14 flex-1 items-center justify-center gap-1 py-2">
            <View className={"rounded-full px-4 py-1 " + (active ? "bg-brand-subtle" : "")}>
              <Icon as={IconType} size={20} className={active ? "text-on-surface" : "text-on-surface-subtle"} />
            </View>
            <Text variant="caption" numberOfLines={1} className={active ? "font-semibold text-on-surface" : "text-on-surface-subtle"}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
