// Okuma ekranının ses çubuğu: tek bir kaynağı çalar, zamanı üst bileşene bildirir, dışarıdan konuma gidilebilir.
import { Button, Icon, Slider, Spinner, Text } from "@kit/ui-native";
import { useAudioPlayer, useAudioPlayerStatus } from "expo-audio";
import { Pause, Play, X } from "lucide-react-native";
import * as React from "react";
import { View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { clock } from "./format";
import { media } from "./server";
import * as store from "./store";
import { Picker } from "./ui";

export type TrackControl = { seek: (t: number, play?: boolean) => void; toggle: () => void; pause: () => void; playing: () => boolean; time: () => number };
const SPEEDS = [0.75, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2].map((n) => ({ value: String(n), label: n + "×" }));

export function Track({ src, label, start = 0, autoplay = false, positionKey, onTime, control, onClose, children }: {
  src: string; label: string; start?: number; autoplay?: boolean; positionKey?: string; onTime: (t: number, playing: boolean) => void;
  control: React.RefObject<TrackControl | null>; onClose?: () => void; children?: React.ReactNode;
}) {
  const inset = useSafeAreaInsets();
  const player = useAudioPlayer(media(src), { updateInterval: 150 });
  const status = useAudioPlayerStatus(player);
  const [speed, setSpeed] = React.useState(String(store.get("speed", 1)));
  const started = React.useRef(false);
  const lastSave = React.useRef(0);
  React.useImperativeHandle(control, () => ({
    seek: (t, play = false) => {
      player.seekTo(Math.max(0, t));
      if (play) player.play();
    },
    toggle: () => (player.playing ? player.pause() : player.play()),
    pause: () => player.pause(),
    playing: () => player.playing,
    time: () => player.currentTime,
  }), [player]);
  React.useEffect(() => {
    if (!status.isLoaded || started.current) return;
    started.current = true;
    const at = start || (positionKey ? store.get(positionKey, 0) : 0);
    if (at > 0) player.seekTo(at);
    if (autoplay) player.play();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status.isLoaded]);
  React.useEffect(() => {
    player.setPlaybackRate(Number(speed) || 1, "high");
  }, [player, speed, status.isLoaded]);
  React.useEffect(() => {
    onTime(status.currentTime, status.playing);
    if (positionKey && status.playing && Date.now() - lastSave.current > 2000) {
      lastSave.current = Date.now();
      store.set(positionKey, status.currentTime);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status.currentTime, status.playing]);
  React.useEffect(() => () => {
    if (positionKey && player.currentTime > 0) store.set(positionKey, player.currentTime);
  }, [player, positionKey]);
  return (
    <View role="region" aria-label={label} className="border-t border-line bg-surface-1 px-4 pt-2" style={{ paddingBottom: inset.bottom + 8 }}>
      <View className="mx-auto w-full max-w-5xl gap-1">
        {children}
        <View className="flex-row items-center gap-2">
          <Button size="icon" aria-label={status.playing ? "Duraklat" : "Oynat"} disabled={!status.isLoaded} onPress={() => (player.playing ? player.pause() : player.play())}>
            {status.isLoaded ? <Icon as={status.playing ? Pause : Play} /> : <Spinner />}
          </Button>
          <Text variant="caption" className="w-12">{clock(status.currentTime)}</Text>
          <Slider className="flex-1" aria-label="Ses konumu" min={0} max={status.duration || 1} step={0.5} value={[status.currentTime]} onValueCommit={([v]) => player.seekTo(v)} />
          <Text variant="caption" className="w-12 text-right">{clock(status.duration)}</Text>
          <Picker label="Hız" value={speed} options={SPEEDS} onChange={(v) => { setSpeed(v); store.set("speed", Number(v)); }} className="w-20" />
          {onClose && <Button variant="ghost" size="icon" aria-label="Sesi kapat" onPress={onClose}><Icon as={X} /></Button>}
        </View>
      </View>
    </View>
  );
}
