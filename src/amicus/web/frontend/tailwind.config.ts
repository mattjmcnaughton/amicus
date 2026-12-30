import type { Config } from "tailwindcss";

// Each colour reads its token from src/kit/tokens.css; color-mix keeps opacity
// modifiers such as bg-card/95 working with CSS variables.
const token = (name: string) =>
  `color-mix(in srgb, var(--color-${name}) calc(<alpha-value> * 100%), transparent)`;

const colors = [
  "ground",
  "ground-deep",
  "card",
  "raised",
  "ink",
  "muted",
  "faint",
  "line",
  "line-strong",
  "edge",
  "pine",
  "pine-strong",
  "pine-soft",
  "on-pine",
  "peach",
  "peach-soft",
  "honey",
  "honey-soft",
  "danger",
  "danger-soft",
  "sky",
  "sky-soft",
  "plum",
  "plum-soft",
  "stone-soft",
];

// The type scale from docs/product/design.md (Type): 12 is the floor, 15 is body,
// 16 for anything typed into, so iOS never zooms.
const fontSize: Record<string, [string, string]> = {
  "2xs": ["0.75rem", "1rem"],
  xs: ["0.8125rem", "1.125rem"],
  sm: ["0.9375rem", "1.375rem"],
  base: ["1rem", "1.5rem"],
  label: ["1.0625rem", "1.375rem"],
  lg: ["1.1875rem", "1.5rem"],
  xl: ["1.375rem", "1.75rem"],
  title: ["1.75rem", "2rem"],
  "3xl": ["2rem", "2.25rem"],
};

export default {
  // Hover styles apply only where a pointer can hover, so a tap on a phone never
  // leaves a control looking hovered.
  future: { hoverOnlyWhenSupported: true },
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: Object.fromEntries(colors.map((name) => [name, token(name)])),
      // The fallback keeps screens that do not load the kit yet on a sans face.
      fontFamily: { sans: "var(--font-sans, ui-sans-serif, system-ui, sans-serif)" },
      fontSize,
      // Nunito Sans draws lighter than its number, so semibold sits at 650.
      fontWeight: { semibold: "650" },
      // Round, never square: 23 for a card, 26 for a button or inset (a pill at a
      // button's height), 22 for an input, 30 for a sheet.
      borderRadius: {
        xl: "1.375rem",
        "2xl": "1.625rem",
        "3xl": "1.4375rem",
        sheet: "1.875rem",
      },
      boxShadow: {
        soft: "var(--shadow-soft)",
        dock: "var(--shadow-dock)",
        pop: "var(--shadow-pop)",
        sheet: "var(--shadow-sheet)",
      },
      transitionTimingFunction: { out: "var(--ease-out)" },
    },
  },
  plugins: [],
} satisfies Config;
