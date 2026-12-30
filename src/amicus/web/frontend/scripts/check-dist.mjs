// Fails the build when development tools reach the production bundle. The
// TanStack Router and Query devtools draw a badge over the app, so they load
// only in development (src/routes/__root.tsx); `pnpm build` runs this last.
import { readFileSync, readdirSync } from "node:fs";

const assets = new URL("../dist/assets/", import.meta.url);
const MARKERS = ["TanStackRouterDevtools", "tsrd-", "ReactQueryDevtools", "tsqd-"];

const found = readdirSync(assets)
  .filter((file) => file.endsWith(".js"))
  .flatMap((file) => {
    const text = file + readFileSync(new URL(file, assets), "utf8");
    return MARKERS.filter((marker) => text.includes(marker)).map((marker) => `${file}: ${marker}`);
  });

if (found.length > 0) {
  console.error(`Devtools are in the production build:\n  ${found.join("\n  ")}`);
  process.exit(1);
}
console.log("check-dist: no devtools in the production build");
