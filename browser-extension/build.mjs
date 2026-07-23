import { cp, mkdir, rm } from "node:fs/promises";
import { build } from "esbuild";

const outdir = "dist";
await rm(outdir, { recursive: true, force: true });
await mkdir(`${outdir}/icons`, { recursive: true });

await build({
  entryPoints: {
    content: "src/content.ts",
    popup: "src/popup.ts",
    options: "src/options.ts"
  },
  bundle: true,
  format: "iife",
  target: "chrome120",
  outdir,
  sourcemap: false,
  minify: false,
  legalComments: "none"
});

await Promise.all([
  cp("manifest.json", `${outdir}/manifest.json`),
  cp("src/popup.html", `${outdir}/popup.html`),
  cp("src/options.html", `${outdir}/options.html`),
  cp("icons/icon.svg", `${outdir}/icons/icon.svg`)
]);
