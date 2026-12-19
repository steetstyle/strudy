import { Button, Icon, Text } from "@kit/ui-native";
import { router } from "expo-router";
import { Bookmark, FolderInput, History, LibraryBig } from "lucide-react-native";
import * as React from "react";
import { View } from "react-native";
import { useServer } from "./server";

export type Page = "all" | "recent" | "saved" | "sources";
const PAGES = [["all", "Kütüphane", LibraryBig], ["recent", "Geçmiş", History], ["saved", "Kaydedilenler", Bookmark]] as const;

/** Üst menü: kütüphane sekmeleri ve (yerel modda) Kaynaklarım. Her ekranda aynı yerde durur. */
export function PageTabs({ current }: { current: Page }) {
  const { health } = useServer();
  const go = (key: Page) => {
    if (key === current) return;
    if (key === "sources") router.navigate("/sources");
    else if (current === "sources") router.navigate({ pathname: "/", params: { tab: key } });
    else router.setParams({ tab: key });
  };
  const tabs: (readonly [Page, string, typeof LibraryBig])[] = [...PAGES, ...(health?.upload ? [["sources", "Kaynaklarım", FolderInput] as const] : [])];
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
