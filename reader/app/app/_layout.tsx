import "@kit/tokens/native/global.css";
import { DMSans_400Regular, DMSans_600SemiBold } from "@expo-google-fonts/dm-sans";
import { SourceSerif4_400Regular } from "@expo-google-fonts/source-serif-4";
import { ThemeProvider, useTheme, type Mode } from "@kit/ui-native";
import { useFonts } from "expo-font";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import * as React from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { ServerProvider, useServer } from "../src/server";
import * as store from "../src/store";
import { Connect } from "../src/connect";
import { RemoteBridge } from "../src/remote";

SplashScreen.preventAutoHideAsync().catch(() => {});
const FONTS = ["DMSans_400Regular", "DMSans_600SemiBold", "SourceSerif4_400Regular"] as const;

function ThemedStatusBar() {
  const { resolvedMode } = useTheme();
  return <StatusBar style={resolvedMode === "dark" ? "light" : "dark"} />;
}

function Gate() {
  const { ready, health, error } = useServer();
  if (!ready) return null;
  // Belirteç isteyen sunucuda oturum yoksa veya sunucuya ulaşılamıyorsa bağlantı ekranı gösterilir.
  if (!health || (health.auth && !health.authorized)) return <Connect reason={error} />;
  return (
    <>
      <Stack screenOptions={{ headerShown: false, fullScreenGestureEnabled: false, title: "Strudy" }} />
      <RemoteBridge />
    </>
  );
}

export default function RootLayout() {
  const [fonts] = useFonts({ DMSans_400Regular, DMSans_600SemiBold, SourceSerif4_400Regular });
  const [hydrated, setHydrated] = React.useState(false);
  React.useEffect(() => {
    store.hydrate().then(() => setHydrated(true));
  }, []);
  React.useEffect(() => {
    if (fonts && hydrated) SplashScreen.hideAsync().catch(() => {});
  }, [fonts, hydrated]);
  const saveTheme = React.useCallback(({ mode }: { mode: Mode }) => store.set("strudy:mode", mode), []);
  if (!fonts || !hydrated) return null;
  return (
    <SafeAreaProvider>
      <ThemeProvider defaultTheme="strudy" defaultMode={store.get<Mode>("strudy:mode", "system")} defaultDensity="touch" fontFamilies={FONTS} onChange={saveTheme}>
        <ThemedStatusBar />
        <ServerProvider>
          <Gate />
        </ServerProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
