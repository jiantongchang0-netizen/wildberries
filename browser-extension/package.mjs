import { createWriteStream } from "node:fs";
import { mkdir } from "node:fs/promises";
import { ZipArchive } from "archiver";

await mkdir("artifacts", { recursive: true });
const outputPath = "artifacts/wb-browser-capture-assistant.zip";
const output = createWriteStream(outputPath);
const archive = new ZipArchive({ zlib: { level: 9 } });

const completed = new Promise((resolve, reject) => {
  output.on("close", resolve);
  output.on("error", reject);
  archive.on("error", reject);
});

archive.pipe(output);
archive.directory("dist", false);
await archive.finalize();
await completed;
