// Dış uygulamalar: Claude ve diğer MCP istemcilerinin bu sunucuya nasıl bağlanacağı ve uygulamayı yönetme izni.
import { Badge, Button, Field, Icon, Switch, Text } from "@kit/ui-native";
import { Copy } from "lucide-react-native";
import * as React from "react";
import { Platform, ScrollView, View } from "react-native";
import { remoteAllowed, setRemoteAllowed, useLastCommand } from "../src/remote";
import { useServer } from "../src/server";
import { AppBar, Notice, Wrap } from "../src/ui";

const TOOLS: [string, string][] = [
  ["library_search", "Kütüphanede makale ve kitap bölümü arar."],
  ["record_details", "Kaydın sürelerini, sesini ve bölüm başlıklarını verir."],
  ["app_open", "Açık uygulamada sayfa veya kayıt açar (dinle, oku, video ders)."],
  ["app_playback", "Oynatır, duraklatır, belirli saniyeye gider, hızı değiştirir."],
  ["app_show", "Uygulamada A2UI kartı gösterir; düğme seçimi geri döner."],
  ["app_state", "Açık sayfayı, oynatma durumunu ve kart seçimlerini okur."],
  ["sources_status", "Kaynaklarım: adım, model ve süre (yerel mod)."],
  ["add_arxiv", "arXiv numarasıyla makale ekler (yerel mod)."],
  ["retry_source", "Başarısız PDF'i yeniden sıraya alır (yerel mod)."],
];

function Snippet({ label, code }: { label: string; code: string }) {
  const [copied, setCopied] = React.useState(false);
  const web = Platform.OS === "web" && typeof navigator !== "undefined" && !!navigator.clipboard;
  return (
    <View className="gap-1">
      <View className="flex-row items-center gap-2">
        <Text variant="label" className="flex-1">{label}</Text>
        {web && (
          <Button size="sm" variant="ghost" aria-label={label + " kopyala"}
            onPress={() => navigator.clipboard.writeText(code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000); })}>
            <Icon as={Copy} /><Text>{copied ? "Kopyalandı" : "Kopyala"}</Text>
          </Button>
        )}
      </View>
      <View className="rounded-md border border-line bg-surface-1 p-3">
        <Text selectable className="font-mono text-body-sm">{code}</Text>
      </View>
    </View>
  );
}

export default function IntegrationsScreen() {
  const { url, health } = useServer();
  const [allowed, setAllowed] = React.useState(remoteAllowed());
  const last = useLastCommand();
  const endpoint = url + (health?.mcp ?? "/mcp");
  const auth = !!health?.auth;
  const header = auth ? ' --header "Authorization: Bearer <BELİRTEÇ>"' : "";
  const json = JSON.stringify({ mcpServers: { strudy: { type: "http", url: endpoint, ...(auth ? { headers: { Authorization: "Bearer <BELİRTEÇ>" } } : {}) } } }, null, 2);
  return (
    <View className="flex-1 bg-surface-2">
      <AppBar title="Dış uygulamalar" backTo="/" />
      <ScrollView contentContainerClassName="pb-8">
        <Wrap className="gap-4 pt-4">
          <Text role="heading" aria-level={1} variant="h1">Dış uygulamalar (MCP)</Text>
          <Text>
            Claude gibi MCP destekleyen uygulamalar bu sunucuya bağlanıp kütüphanede arayabilir, kayıt açıp oynatabilir,
            bu ekranda kart gösterip seçimini okuyabilir. Bağlantı seçili sunucuya yapılır: yerel bilgisayardaki Strudy veya
            yayındaki sunucu. Bu sunucuya bağlı web ve mobil uygulamalar komutları alır.
          </Text>
          {!health?.remote ? (
            <Notice tone="warning">Bu sunucu MCP desteklemiyor. Strudy'yi güncelleyip yeniden başlat.</Notice>
          ) : (
            <>
              <Snippet label="MCP adresi (Streamable HTTP)" code={endpoint} />
              <Snippet label="Claude Code" code={`claude mcp add --transport http strudy ${endpoint}${header}`} />
              <Snippet label="Diğer istemciler (.mcp.json)" code={json} />
              <Notice tone={auth ? "neutral" : "warning"}>
                {auth
                  ? "<BELİRTEÇ> yerine sunucunun STRUDY_ACCESS_TOKEN değerini yaz. Belirteci yalnızca güvendiğin uygulamalara ver: uygulamayı yönetebilirler."
                  : "Bu sunucuda belirteç tanımlı değil: MCP yalnızca bu bilgisayardan açılır. Başka cihazlardan bağlanmak için .env dosyasında STRUDY_ACCESS_TOKEN tanımla."}
              </Notice>
              <Field label="Uygulamayı yönetme izni" description="Kapalıyken bu cihaz dış komutları (sayfa açma, oynatma, kart) almaz. Okuma araçları çalışmaya devam eder.">
                <View className="flex-row items-center gap-2">
                  <Switch checked={allowed} onCheckedChange={(v: boolean) => { setAllowed(v); setRemoteAllowed(v); }} aria-label="Uygulamayı yönetme izni" />
                  <Text>{allowed ? "Açık" : "Kapalı"}</Text>
                </View>
              </Field>
              {last && (
                <View className="flex-row flex-wrap items-center gap-2">
                  <Text variant="caption">Son komut:</Text>
                  <Badge tone="brand"><Text>{last.type === "playback" ? "oynatma · " + last.action : last.type === "navigate" ? "aç · " + last.path : last.type === "surface" ? "kart" : "yenile"}</Text></Badge>
                  <Text variant="caption">{new Date(last.at * 1000).toLocaleTimeString("tr-TR")}</Text>
                </View>
              )}
              <Text role="heading" aria-level={2} variant="h3">Araçlar</Text>
              <View role="list" className="gap-2">
                {TOOLS.map(([name, text]) => (
                  <View key={name} role="listitem" className="flex-row flex-wrap gap-2">
                    <Text className="font-mono text-body-sm">{name}</Text>
                    <Text className="flex-1 text-on-surface-subtle">{text}</Text>
                  </View>
                ))}
              </View>
              {!health.upload && <Text variant="caption">Yerel mod araçları yalnızca Strudy'nin çalıştığı bilgisayardan kullanılabilir.</Text>}
            </>
          )}
        </Wrap>
      </ScrollView>
    </View>
  );
}
