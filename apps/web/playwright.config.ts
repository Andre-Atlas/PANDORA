import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

/**
 * Ponta a ponta contra o ambiente local de homologação (`scripts/homolog.sh`):
 * API, banco, RAG e modelos de verdade. Não roda no CI, que não tem os modelos.
 */
export const ARQUIVOS = path.resolve(__dirname, "../../docs/entregas/05-agentes-multimodais/demo/arquivos_exemplo");

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./e2e-resultados/artefatos",
  timeout: 240_000,
  // Respostas com modelo local levam dezenas de segundos.
  expect: { timeout: 30_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"], ["json", { outputFile: "e2e-resultados/relatorio.json" }]],
  use: {
    baseURL: process.env.PANDORA_WEB_URL ?? "http://localhost:3000",
    locale: "pt-BR",
    timezoneId: "America/Sao_Paulo",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        // O "microfone" do teste toca um arquivo de voz pelo Web Audio (ver `e2e/microfone.ts`).
        launchOptions: { args: ["--autoplay-policy=no-user-gesture-required"] },
      },
    },
  ],
});
