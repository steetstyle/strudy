const path = require("node:path");
const { getDefaultConfig } = require("expo/metro-config");
const { withNativeWind } = require("nativewind/metro");

const config = getDefaultConfig(__dirname);

// Kit'in Expo örneğindeki kural: NativeWind stilleri modül durumunda tutar. pnpm bir paketi iki kez kurarsa
// @kit/ui-native bileşenleri stilsiz kalır. Bu paketler her zaman uygulamanın kopyasından çözülür.
const SINGLETONS = ["nativewind", "react-native-css-interop", "react", "react-native", "react-native-reanimated", "react-native-worklets", "react-native-safe-area-context", "react-native-svg"];
const singleton = (name) => SINGLETONS.find((s) => name === s || name.startsWith(`${s}/`));
const defaultResolve = config.resolver.resolveRequest;
config.resolver.resolveRequest = (context, moduleName, platform) => {
  const resolve = defaultResolve ?? context.resolveRequest;
  if (singleton(moduleName)) {
    return resolve({ ...context, originModulePath: path.join(__dirname, "package.json") }, moduleName, platform);
  }
  return resolve(context, moduleName, platform);
};

module.exports = withNativeWind(config, { input: require.resolve("@kit/tokens/native/global.css") });
