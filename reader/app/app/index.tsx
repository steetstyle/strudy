import { A2uiSurface, DecisionFlow } from "@kit/a2ui/native";
import {
  Button, Collapsible, CollapsibleContent, CollapsibleTrigger, Empty, EmptyContent, EmptyHeader, EmptyMedia, EmptyTitle,
  Icon, Input, Progress, Spinner, Text,
} from "@kit/ui-native";
import { useAudioPlayer, useAudioPlayerStatus } from "expo-audio";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";
import {
  ArrowDownToLine, AudioLines, Bookmark, BookOpen, ChevronRight, Clapperboard, Ellipsis, Headphones, Pause, Play, Search, Server, X,
} from "lucide-react-native";
import * as React from "react";
import { FlatList, Platform, Pressable, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { entry, menu, type Choice, type Entry, type Library, type Media } from "../src/actions";
import { ServerPicker } from "../src/connect";
import { BottomTabs, PageTabs, useNarrow } from "../src/tabs";
import { duration, fold, parts } from "../src/format";
import { media, useJson, useServer } from "../src/server";
import * as store from "../src/store";
import { AppBar, Cover, Notice, openExternal, Picker, Segments, Sheet, ThemeToggle, useSurface, Wrap } from "../src/ui";

type Page = "all" | "recent" | "saved";
const PAGES: Page[] = ["all", "recent", "saved"];
const KINDS = [["all", "Tümü"], ["paper", "Makaleler"], ["book", "Kitap bölümleri"]] as const;
const SORTS = [{ value: "default", label: "Varsayılan sıra" }, { value: "short", label: "En kısa süre" }, { value: "title", label: "Başlık A–Z" }];

function statusLabel(lib?: Library) {
  const q = lib?.status;
  if (!q) return "Arşiv";
  if (q.errors) return q.errors + " dosya bekliyor";
  if (q.phase === "Üretiliyor") return "Üretiliyor · " + q.current;
  return q.phase === "İzleniyor" && q.updated && Date.now() / 1000 - q.updated < 150 ? "Yerel üretim açık" : "Arşiv";
}

function Editions({ item, open, explain }: { item: Entry; open: (a: Choice) => void; explain: boolean }) {
  const processor = useSurface(menu(item), (name, context) => {
    if (name !== "open") return;
    const action = item.actions.find((a) => a.key === context.key);
    if (action) open(action);
  }, "tr-TR", [item]);
  if (!processor) return null;
  return (
    <>
      <A2uiSurface processor={processor} surfaceId="editions" />
      {explain && (
        <Collapsible>
          <CollapsibleTrigger asChild>
            <Button variant="ghost" className="self-start">
              <Text>Karar akışı</Text>
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <DecisionFlow processor={processor} surfaceId="editions" locale="tr-TR" />
          </CollapsibleContent>
        </Collapsible>
      )}
    </>
  );
}

function MiniPlayer({ clip, close }: { clip: { name: string; src: string }; close: () => void }) {
  const inset = useSafeAreaInsets();
  // Dar ekranda altında sekme çubuğu var; güvenli alan boşluğunu o bırakır.
  const narrow = useNarrow();
  const player = useAudioPlayer(media(clip.src), { updateInterval: 500 });
  const status = useAudioPlayerStatus(player);
  React.useEffect(() => {
    player.play();
  }, [player]);
  return (
    <View role="region" aria-label="Ses oynatıcı" className="border-t border-line bg-surface-1 px-4 pt-2" style={{ paddingBottom: (narrow ? 0 : inset.bottom) + 8 }}>
      <View className="mx-auto w-full max-w-5xl flex-row items-center gap-3">
        <Button size="icon" aria-label={status.playing ? "Duraklat" : "Oynat"} onPress={() => (status.playing ? player.pause() : player.play())}>
          <Icon as={status.playing ? Pause : Play} />
        </Button>
        <View className="flex-1 gap-1">
          <Text numberOfLines={1} className="text-label">{clip.name}</Text>
          <Progress value={status.duration ? (status.currentTime / status.duration) * 100 : 0} aria-label="Dinleme ilerlemesi" />
          <Text variant="caption">{status.isBuffering && !status.playing ? "Yükleniyor…" : duration(status.currentTime) + " / " + duration(status.duration)}</Text>
        </View>
        <Button variant="ghost" size="icon" aria-label="Dinlemeyi kapat" onPress={close}>
          <Icon as={X} />
        </Button>
      </View>
    </View>
  );
}

export default function LibraryScreen() {
  const params = useLocalSearchParams<{ tab?: string; decisions?: string }>();
  const tab: Page = PAGES.includes(params.tab as Page) ? (params.tab as Page) : "all";
  const { data, error, reload } = useJson<Library>("/api/v1/library", 15000);
  const { health, url } = useServer();
  const [kind, filter] = React.useState("all");
  const [query, search] = React.useState("");
  const [sort, order] = React.useState("default");
  const [saved, save] = React.useState(() => store.get<string[]>("strudy:saved", []));
  const [selected, show] = React.useState<Entry>();
  const [clip, play] = React.useState<{ name: string; src: string }>();
  const [server, showServer] = React.useState(false);
  const [revision, refresh] = React.useReducer((x: number) => x + 1, 0);
  const explain = params.decisions === "1";

  // Dinleme ekranından dönünce konumlar ve yer imleri yeniden okunur.
  useFocusEffect(React.useCallback(() => {
    save(store.get("strudy:saved", []));
    refresh();
  }, []));

  const items = React.useMemo(() => {
    if (!data) return [];
    const rows = data.rows.map((r, i) => entry(data, r, i, saved));
    if (data.whole) rows.unshift(entry(data, { id: "whole", kind: "book", title: data.whole.title, questions: 0, manual: 0 } as Media, 0, saved));
    return rows;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, saved, revision]);
  const recent = items.filter((e) => e.at > 0).sort((a, b) => b.updated - a.updated);
  const group = tab === "recent" ? recent : tab === "saved" ? items.filter((i) => i.saved) : items;
  const q = fold(query.trim());
  const entries = group.filter((e) => (kind === "all" || e.row.kind === kind) && fold(e.row.title + " " + e.row.id).includes(q));
  const films = tab === "all" && kind !== "book"
    ? data?.illustrated?.filter((film) => fold(film.title).includes(q)) ?? [] : [];
  const hero = tab === "all" && !q && kind === "all" ? recent.at(0) ?? entries.find((i) => i.row.id === "whole") : undefined;
  const list = entries.filter((i) => i !== hero);
  if (sort === "short") list.sort((a, b) => (a.track?.duration ?? Infinity) - (b.track?.duration ?? Infinity));
  if (sort === "title") list.sort((a, b) => a.row.title.localeCompare(b.row.title, "tr", { numeric: true }));

  function bookmark(e: Entry) {
    const ids = saved.includes(e.row.id) ? saved.filter((k) => k !== e.row.id) : [...saved, e.row.id];
    save(ids);
    store.set("strudy:saved", ids);
  }
  function open(action: Choice) {
    if (!selected) return;
    if (action.inline && action.media) play({ name: parts(selected.row.title)[0], src: action.media });
    else if (action.media) openExternal(action.media, action.download ? "" : undefined);
    else if (action.route) router.push({ pathname: action.route.pathname, params: { ...action.route.params, ...(action.group === "listen" ? { play: "1" } : {}) } } as never);
    show(undefined);
  }
  const star = (e: Entry) => (
    <Button variant="ghost" size="icon" onPress={() => bookmark(e)} aria-label={(e.saved ? "Kaydı kaldır · " : "Kaydet · ") + e.row.title} aria-pressed={e.saved}>
      <Icon as={Bookmark} fill={e.saved ? "currentColor" : "none"} />
    </Button>
  );
  const playing = !!hero && hero.at > 0;
  const status = statusLabel(data);
  const heading = tab === "all" ? "Kütüphanem" : tab === "recent" ? "Dinleme geçmişi" : "Kaydedilenler";

  const header = (
    <Wrap className="gap-4 pb-2 pt-4">
      <PageTabs current={tab} />
      <Text role="heading" aria-level={1} variant="h1">{heading}</Text>
      <View className="flex-row items-center gap-2 rounded-md border border-line-input bg-surface-1 px-3">
        <Icon as={Search} className="text-on-surface-subtle" />
        <Input className="flex-1 border-0 bg-transparent px-0" aria-label="Başlık veya yazar ara" placeholder="Başlık veya yazar ara" value={query} onChangeText={search} />
        {query ? (
          <Button variant="ghost" size="icon-sm" aria-label="Aramayı temizle" onPress={() => search("")}>
            <Icon as={X} />
          </Button>
        ) : null}
      </View>
      {error && (
        <View className="flex-row flex-wrap items-center gap-2">
          <Notice tone="negative">Kütüphane güncellenemedi. {error}</Notice>
          <Button variant="secondary" size="sm" onPress={reload}><Text>Tekrar dene</Text></Button>
        </View>
      )}
      {!data && !error && (
        <View role="status" className="flex-row items-center gap-2"><Spinner /><Text>Kütüphane açılıyor…</Text></View>
      )}
      {films.map((film) => (
        <Pressable key={film.id} role="link" accessibilityLabel={film.title}
          className="flex-row items-center gap-3 rounded-lg bg-brand p-inset-card"
          onPress={() => router.push({ pathname: "/lesson", params: { id: film.id } })}>
          <Icon as={Clapperboard} className="text-on-brand" size={28} />
          <View className="flex-1 gap-1">
            <Text className="text-label text-on-brand">Animasyonlu ders · {duration(film.duration)}</Text>
            <Text className="text-heading-lg text-on-brand">{film.title}</Text>
          </View>
          <Icon as={Play} className="text-on-brand" />
        </Pressable>
      ))}
      {hero && (
        <View role="region" aria-label={playing ? "Son dinleme" : "Kitap özeti"} className="gap-3 rounded-lg bg-brand p-inset-card">
          <View className="flex-row items-center gap-2">
            <Icon as={Headphones} className="text-on-brand" />
            <Text className="text-label text-on-brand">{playing ? "Kaldığın yerden" : hero.row.id === "whole" ? "Kapsamlı kitap özeti" : "Kapsamlı özet"}</Text>
          </View>
          <Pressable role="link" onPress={() => router.push(hero.route as never)}>
            <Text role="heading" aria-level={2} className="text-heading-lg text-on-brand">{parts(hero.row.title)[0]}</Text>
          </Pressable>
          <Text className="text-on-brand opacity-90">
            {hero.row.id === "whole" ? data?.whole?.chapters.length + " bölüm" : parts(hero.row.title)[1] || "Kitap bölümü"} · {duration((hero.track?.duration ?? 0) - hero.at)}{playing ? " kaldı" : ""}
          </Text>
          {playing && <Progress value={(hero.at / (hero.track?.duration || 1)) * 100} aria-label="Dinleme ilerlemesi" />}
          <View className="flex-row flex-wrap items-center gap-2">
            <Button variant="secondary" onPress={() => router.push({ pathname: hero.route.pathname, params: { ...hero.route.params, play: "1" } } as never)}>
              <Icon as={Play} /><Text>{playing ? "Devam et" : "Dinle"}</Text>
            </Button>
            <Button variant="ghost" onPress={() => router.push(hero.route as never)}>
              <Icon as={BookOpen} className="text-on-brand" /><Text className="text-on-brand">Oku</Text>
            </Button>
            {star(hero)}
            {hero.row.id !== "whole" ? (
              <Button variant="ghost" size="icon" aria-label={"Seçenekler · " + parts(hero.row.title)[0]} onPress={() => show(hero)}><Icon as={Ellipsis} className="text-on-brand" /></Button>
            ) : data?.whole ? (
              <Button variant="ghost" size="icon" aria-label="Kitap özetini indir" onPress={() => openExternal("/output/updated/" + data.whole!.audio, "")}><Icon as={ArrowDownToLine} className="text-on-brand" /></Button>
            ) : null}
          </View>
        </View>
      )}
      <View className="flex-row flex-wrap items-center justify-between gap-2">
        <Segments label="Kaynak türü" value={kind as (typeof KINDS)[number][0]} options={KINDS} onChange={filter} />
        <Picker label="Kayıtları sırala" value={sort} options={SORTS} onChange={order} className="min-w-44" />
      </View>
      {data && <Text className="sr-only" role="status">{entries.length} kayıt</Text>}
      {data && !films.length && list.length === 0 && !hero && (
        <Empty>
          <EmptyHeader>
            <EmptyMedia><Icon as={Bookmark} /></EmptyMedia>
            <EmptyTitle>{q ? "Eşleşen kayıt yok" : tab === "saved" ? "Henüz bir kayıt eklemedin" : tab === "recent" ? "Dinlemeye başladığında burada görünecek" : "Kayıt bulunamadı"}</EmptyTitle>
          </EmptyHeader>
          <EmptyContent>
            <Button variant="secondary" onPress={() => { search(""); filter("all"); router.setParams({ tab: "all" }); }}><Text>Kütüphaneyi göster</Text></Button>
          </EmptyContent>
        </Empty>
      )}
    </Wrap>
  );

  return (
    <View className="flex-1 bg-surface-2">
      <AppBar>
        <Button variant="ghost" size="sm" onPress={() => openExternal("/output/updated/quality.html")} aria-label={status + " · Dinleme kontrolü"}>
          <Icon as={AudioLines} />
          <Text className="hidden sm:flex">{status}</Text>
        </Button>
        <Button variant="ghost" size="icon" aria-label="Sunucu seç" onPress={() => showServer(true)}><Icon as={Server} /></Button>
        <ThemeToggle />
      </AppBar>
      <FlatList
        data={list}
        keyExtractor={(e) => e.row.id}
        ListHeaderComponent={header}
        contentContainerClassName="pb-6"
        renderItem={({ item: e }) => {
          const [title, author] = parts(e.row.title);
          return (
            <Wrap>
              <View className="flex-row items-center gap-3 border-b border-line py-3">
                <Pressable role="link" className="flex-1 flex-row items-center gap-3" onPress={() => router.push(e.route as never)} aria-label={title}>
                  <Cover index={e.index} book={e.row.kind === "book"} size={52} />
                  <View className="flex-1 gap-1">
                    <Text role="heading" aria-level={2} className="text-heading-sm" numberOfLines={2}>{title}</Text>
                    <Text className="text-on-surface-subtle" numberOfLines={1}>{author || (e.row.id === "whole" ? "Kitap özeti" : "Kitap bölümü")}</Text>
                    <View className="flex-row flex-wrap gap-3">
                      {e.track && <View className="flex-row items-center gap-1"><Icon as={Headphones} size={14} className="text-on-surface-subtle" /><Text variant="caption">{duration(e.track.duration - e.at)}{e.at ? " kaldı" : ""}</Text></View>}
                      {e.row.questions > 0 && <View className="flex-row items-center gap-1"><Icon as={BookOpen} size={14} className="text-on-surface-subtle" /><Text variant="caption">{e.row.questions} soru</Text></View>}
                    </View>
                    {e.at > 0 && <Progress value={(e.at / (e.track?.duration || 1)) * 100} aria-label="Dinleme ilerlemesi" className="h-1" />}
                  </View>
                </Pressable>
                {star(e)}
                <Button size="icon" variant="ghost" aria-label={"Seçenekler · " + title} onPress={() => show(e)}><Icon as={Ellipsis} /></Button>
              </View>
            </Wrap>
          );
        }}
        ListFooterComponent={
          <Wrap className="flex-row flex-wrap gap-2 py-4">
            <Button variant="link" onPress={() => openExternal("/output/updated/quality.html")}><Icon as={AudioLines} /><Text>Dinleme kontrolü</Text></Button>
            <Button variant="link" onPress={() => router.push("/review")}><Icon as={Clapperboard} /><Text>Sahne incelemesi</Text></Button>
            <Button variant="link" onPress={() => router.push({ pathname: "/read", params: { id: data?.rows[0]?.id ?? "" } })} disabled={!data?.rows.length}><Text>Tam metin okuyucu</Text><Icon as={ChevronRight} /></Button>
          </Wrap>
        }
      />
      <Sheet
        open={!!selected}
        onClose={() => show(undefined)}
        title={selected ? parts(selected.row.title)[0] : ""}
        description={selected ? (selected.row.kind === "book" ? "Kitap" : "Makale") + (selected.row.manual ? " · " + selected.row.manual + " bölümde PDF kontrolü" : "") : undefined}
      >
        {selected && <Editions item={selected} open={open} explain={explain} />}
      </Sheet>
      <Sheet open={server} onClose={() => showServer(false)} title="Sunucu" description={"Bağlı: " + url.replace(/^https?:\/\//, "")}>
        <ServerPicker onDone={() => showServer(false)} />
      </Sheet>
      {clip && <MiniPlayer key={clip.src} clip={clip} close={() => play(undefined)} />}
      <BottomTabs current={tab} />
    </View>
  );
}
