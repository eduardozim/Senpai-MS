import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}", "plugins/**/*.ts"],
      // main.tsx só liga o app ao navegador; esquema.d.ts é gerado; motor/worker.ts cria o Web Worker real, que o jsdom não roda;
      // analise/fonte-video.ts precisa de um decodificador de vídeo, que o jsdom não tem (o E2E a exercita no Chromium);
      // analise/camera.ts precisa de câmera, MediaRecorder e vídeo, que o jsdom não tem (o E2E usa a câmera falsa);
      // fitas/leitor.ts também decodifica vídeo (medido no Chrome com vídeos reais: docs/F09-laboratorio-ia.md).
      exclude: [
        "src/main.tsx",
        "src/api/esquema.d.ts",
        "src/motor/worker.ts",
        "src/importacao/worker.ts",
        "src/importacao/hash.worker.ts",
        "src/analise/fonte-video.ts",
        "src/analise/camera.ts",
        "src/fitas/leitor.ts",
      ],
      reporter: ["text", "json-summary"],
      thresholds: { lines: 80, branches: 80, functions: 80, statements: 80 },
    },
  },
});
