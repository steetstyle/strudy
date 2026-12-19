import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Icon, Input, Separator, Text } from "@kit/ui-native";
import { router } from "expo-router";
import { Check, Plug, Trash2 } from "lucide-react-native";
import * as React from "react";
import { Platform, ScrollView, View } from "react-native";
import { useServer } from "./server";
import { Brand, Notice } from "./ui";

const web = Platform.OS === "web";
const here = web && typeof location !== "undefined" ? location.origin : "";
const host = (url: string) => url.replace(/^https?:\/\//, "");

/** Sunucu seçici: kayıtlı sunucular arasında geçiş, yeni sunucu ve erişim belirteci. */
export function ServerPicker({ reason, onDone }: { reason?: string; onDone?: () => void }) {
  const { url, health, servers, connect, forget, refresh } = useServer();
  const [address, setAddress] = React.useState(url);
  const [token, setToken] = React.useState("");
  const [busy, setBusy] = React.useState<string>();
  const [error, setError] = React.useState("");
  const needsToken = !!health?.auth && !health.authorized;
  const choices = [...(here ? [here] : []), ...servers.filter((s) => s !== here)];

  async function go(target: string, secret = "") {
    setBusy(target);
    setError("");
    try {
      await connect(target, secret);
      refresh();
      setToken("");
      onDone?.();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <View className="gap-4">
      {reason && !needsToken ? <Notice tone="warning">{reason}</Notice> : null}
      {choices.length > 0 && (
        <View role="list" aria-label="Kayıtlı sunucular" className="gap-2">
          <Text variant="label">Kayıtlı sunucular</Text>
          {choices.map((s) => (
            <View key={s} role="listitem" className="flex-row items-center gap-2 rounded-md border border-line px-3 py-2">
              <View className="flex-1">
                <Text numberOfLines={1}>{host(s)}</Text>
                {s === here && <Text variant="caption">Uygulamanın açıldığı sunucu</Text>}
              </View>
              {s === url && !error ? (
                <Badge tone="positive"><Icon as={Check} /><Text>Bağlı</Text></Badge>
              ) : (
                <Button size="sm" variant="secondary" loading={busy === s} disabled={!!busy} onPress={() => go(s)}>
                  <Text>Bağlan</Text>
                </Button>
              )}
              {s !== here && (
                <Button size="icon-sm" variant="ghost" aria-label={host(s) + " sunucusunu kaldır"} disabled={!!busy} onPress={() => forget(s)}>
                  <Icon as={Trash2} />
                </Button>
              )}
            </View>
          ))}
        </View>
      )}
      {choices.length > 0 && <Separator />}
      <Field label="Sunucu adresi" description="Örnek: https://strudy.example.com veya http://192.168.1.20:8765">
        <Input value={address} onChangeText={setAddress} autoCapitalize="none" autoCorrect={false} keyboardType="url" inputMode="url" placeholder="https://" />
      </Field>
      <Field label="Erişim belirteci" description={needsToken ? "Bu sunucu belirteç istiyor. Belirteci sunucuyu kuran kişiden al." : "Sunucuda STRUDY_ACCESS_TOKEN tanımlıysa gerekir."}>
        <Input value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" autoCorrect={false} onSubmitEditing={() => go(address, token)} />
      </Field>
      {error ? <Notice tone="negative">{error}</Notice> : null}
      <Button loading={busy === address} disabled={!!busy || !address.trim()} onPress={() => go(address, token)}>
        <Text>{address.trim().replace(/\/+$/, "") === url ? "Bağlan" : "Ekle ve bağlan"}</Text>
      </Button>
      {health?.remote && onDone && (
        <Button variant="outline" onPress={() => { onDone(); router.push("/integrations"); }}>
          <Icon as={Plug} /><Text>Dış uygulamalar (MCP)</Text>
        </Button>
      )}
      <Text variant="caption">
        {web
          ? "Başka bir sunucuya bağlanmak için o sunucunun .env dosyasında STRUDY_ALLOWED_ORIGINS içinde " + (here || "bu adres") + " bulunmalı. Belirteç bu tarayıcıda saklanır."
          : "Belirteç bu cihazın güvenli deposunda, sunucu başına ayrı saklanır."}
      </Text>
    </View>
  );
}

/** Sunucuya ulaşılamadığında veya belirteç gerektiğinde tam ekran gösterilir. */
export function Connect({ reason }: { reason?: string }) {
  return (
    <ScrollView className="flex-1 bg-surface-2" contentContainerClassName="flex-grow items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <View className="flex-row items-center gap-2">
            <Brand size={32} />
            <CardTitle>Strudy sunucusu</CardTitle>
          </View>
          <CardDescription>Kütüphanenin bulunduğu sunucuyu seç veya adresini gir.</CardDescription>
        </CardHeader>
        <CardContent>
          <ServerPicker reason={reason} />
        </CardContent>
      </Card>
    </ScrollView>
  );
}
