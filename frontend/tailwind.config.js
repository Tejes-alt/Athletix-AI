/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Obsidian Performance System (source of truth from approved Figma)
        obsidian: "#090B0F",
        surface: "#10141B",
        elevated: "#161C25",
        "surface-2": "#1C2430",
        lime: {
          DEFAULT: "#C6F36A",
          dim: "#9DC44C",
          soft: "#1A2411",
        },
        cyan: {
          DEFAULT: "#56D6E8",
          dim: "#38AFC0",
          soft: "#102329",
        },
        ink: "#F1F4F7",
        // Semantic & legacy-compatible aliases mapped to Obsidian Performance
        night: "#090B0F",
        panel: "#10141B",
        raised: "#161C25",
        line: "#28313D",
        edge: "#364152",
        muted: "#8793A3",
        violet: "#9B8CF5",
        good: "#C6F36A",
        emerald: "#4ADE80",
        warn: "#F5B841",
        danger: "#F06A6A",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        display: ["Space Grotesk", "Inter", "system-ui", "sans-serif"],
        mono: ["IBM Plex Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        card: "14px",
        panel: "18px",
      },
      boxShadow: {
        panel: "0 1px 0 0 rgba(241, 244, 247, 0.03) inset",
        lift: "0 12px 32px -12px rgba(0, 0, 0, 0.65)",
      },
      backgroundImage: {
        "obs-grid":
          "linear-gradient(to right, rgba(241,244,247,0.045) 1px, transparent 1px), linear-gradient(to bottom, rgba(241,244,247,0.045) 1px, transparent 1px)",
      },
      backgroundSize: {
        "obs-grid": "28px 28px",
      },
    },
  },
};
