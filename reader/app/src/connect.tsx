import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Input, Text } from "@kit/ui-native";
import * as React from "react";
import { Platform, ScrollView, View } from "react-native";
import { useServer } from "./server";
import { Brand, Notice } from "./ui";

/** Sunucu adresi ve erişim belirteci. Web derlemesinde adres sunucunun kendisidir, yalnızca belirteç sorulur. */
export function Connect({ reason }: { reason?: string }) {
  const { url, health, connect, refresh } = useServer();
  const [address, setAddress] = React.useState(url);
  const [token, setToken] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const web = Platform.OS === "web";
  const needsToken = !!health?.auth;
  async function submit() {
    setBusy(true);
    setError("");
    try {
      await connect(address, token);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <ScrollView className="flex-1 bg-surface-2" contentContainerClassName="flex-grow items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <View className="flex-row items-center gap-2">
            <Brand size={32} />
            <CardTitle>Strudy sunucusu</CardTitle>
          </View>
          <CardDescription>
            {needsToken ? "Bu sunucu erişim belirteci istiyor. Belirteci sunucuyu kuran kişiden al." : "Kütüphanenin bulunduğu sunucunun adresini gir."}
          </CardDescription>
        </CardHeader>
        <CardContent className="gap-4">
          {reason && !needsToken ? <Notice tone="warning">{reason}</Notice> : null}
          {(!web || !health) && (
            <Field label="Sunucu adresi" description="Örnek: https://strudy.example.com veya http://192.168.1.20:8765">
              <Input value={address} onChangeText={setAddress} autoCapitalize="none" autoCorrect={false} keyboardType="url" inputMode="url" placeholder="https://" />
            </Field>
          )}
          <Field label="Erişim belirteci" description={needsToken ? undefined : "Sunucuda STRUDY_ACCESS_TOKEN tanımlıysa gerekir."}>
            <Input value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" autoCorrect={false} onSubmitEditing={submit} />
          </Field>
          {error ? <Notice tone="negative">{error}</Notice> : null}
          <Button loading={busy} onPress={submit}>
            <Text>Bağlan</Text>
          </Button>
          {!web && <Text variant="caption">Belirteç bu cihazın güvenli deposunda saklanır.</Text>}
        </CardContent>
      </Card>
    </ScrollView>
  );
}
