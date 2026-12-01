import react from "@vitejs/plugin-react";
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    // O ponta a ponta é do Playwright e precisa do ambiente no ar.
    exclude: [...configDefaults.exclude, "e2e/**"],
  },
});
