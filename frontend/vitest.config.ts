import path from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: {
    alias: {
      "@": path.resolve(__dirname),
    },
  },
  test: {
    maxWorkers: 1,
    minWorkers: 1,
    setupFiles: ["./tests/setup.ts"],
  },
});
