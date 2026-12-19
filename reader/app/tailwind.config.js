/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./src/**/*.{ts,tsx}",
    "./.kit/ui-native/src/**/*.{ts,tsx}",
    "./.kit/a2ui/src/native/**/*.{ts,tsx}",
    "./.kit/a2ui/src/react/**/*.{ts,tsx}",
  ],
  presets: [require("nativewind/preset"), require("@kit/tokens/native/preset")],
};
