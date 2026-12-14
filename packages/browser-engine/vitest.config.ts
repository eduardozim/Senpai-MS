import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["tests/**/*.test.ts"],
    testTimeout: 60_000,
    coverage: {
      provider: "v8",
      include: ["src/**/*.ts", "poc/**/*.ts"],
      // Os workers e as páginas (main.ts, bench.ts) só ligam a lógica testada ao navegador; vite.config.ts é configuração.
      exclude: [
        "src/worker.ts",
        "poc/main.ts",
        "poc/bench.ts",
        "poc/benchWorker.ts",
        "poc/consoleTap.ts",
        "poc/env.d.ts",
        "poc/vite.config.ts",
      ],
      reporter: ["text", "json-summary"],
      thresholds: { lines: 80, branches: 80, functions: 80, statements: 80 },
    },
  },
});
