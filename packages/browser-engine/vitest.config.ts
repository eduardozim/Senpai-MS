import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["tests/**/*.test.ts"],
    testTimeout: 60_000,
    coverage: {
      provider: "v8",
      include: ["src/**/*.ts", "poc/**/*.ts"],
      // worker.ts e poc/main.ts só ligam a lógica (testada) ao Web Worker e à tela; vite.config.ts é configuração.
      exclude: ["src/worker.ts", "poc/main.ts", "poc/vite.config.ts"],
      reporter: ["text", "json-summary"],
      thresholds: { lines: 80, branches: 80, functions: 80, statements: 80 },
    },
  },
});
