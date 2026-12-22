/**
 * E2E local (F07-03, #138; decisão AA11): o sistema (Vite, 5173) e o site (Vite, 5175) contra a API do Compose
 * (8080), com banco e trabalhador reais. Pré-requisitos em docs/SETUP.md, seção 16. Desde a F07-08b (#162; HH7),
 * roda também no CI, contra o Compose no runner; o e2e/nginx.spec.ts confere o site e o sistema servidos pelo nginx.
 */
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/preparo.mjs",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
    locale: "pt-BR",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: "npm run dev", url: "http://localhost:5173/config.json", reuseExistingServer: true },
    { command: "npm run dev --prefix ../site", url: "http://localhost:5175/", reuseExistingServer: true },
  ],
});
