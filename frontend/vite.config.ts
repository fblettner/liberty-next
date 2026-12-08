import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built `dist/` is served as static by the FastAPI backend (liberty/main.py).
// In dev (`npm run dev`), proxy the API paths to a backend on :8000.
const backend = "http://127.0.0.1:8000";
const proxied = ["/api", "/auth", "/ai", "/admin", "/health", "/info", "/docs", "/openapi.json", "/manifest.webmanifest"];

export default defineConfig({
  // Relative asset URLs: they resolve against index.html's <base href>, which the server sets from
  // [app] base_path — the same build runs at the site root or under a reverse-proxy sub-path.
  base: "./",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(proxied.map((p) => [p, { target: backend, changeOrigin: true }])),
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Vendor split (same groups as nomaubl): the heavy libraries get their own long-cached chunks instead of riding
    // whichever page chunk imports them first. Monaco is loaded only by the SQL editor (lazy — see
    // common/SchemaForm.tsx); the two locale files leave the entry too. The size limit sits just above Monaco
    // (2.8 MB since Monaco 0.58 — its editor core, no optional feature —, lazy): below it the warning fired at every build
    // for that one chunk. What matters is what the first
    // page loads (≈ 440 kB gzip: react, locales, table, socket and the entry) — measure it after a change here.
    chunkSizeWarningLimit: 3000,
    // Rolldown (Vite 8): the vendor groups as `codeSplitting` groups — `manualChunks` is deprecated there, and its
    // compatibility layer no longer pinned Vite's helpers: `\0vite/preload-helper` (the dynamic-import helper nearly
    // every chunk imports) landed in `monaco`, which made the 2.3 MB editor a STATIC dependency of the entry again.
    // The highest priority wins; the helpers are pinned to the always-loaded `react` chunk.
    rolldownOptions: {
      output: {
        codeSplitting: {
          // The highest priority wins a module. React (and the helpers) first: a library's group takes its own
          // dependencies with it, so React must be claimed before @monaco-editor/react or recharts would take it.
          groups: [
            { name: "react", test: /^\0|vite\/preload-helper|commonjsHelpers/, priority: 110 },
            // named one by one: a `react*` pattern would take react-redux too (recharts' own), and with it redux;
            // use-sync-external-store (React's) is shared by react-redux and TanStack 9's store — it must not go to recharts
            { name: "react", test: /node_modules[\\/](react|react-dom|react-router|react-router-dom|react-is|scheduler|use-sync-external-store|@emotion[\\/][^\\/]+|i18next|react-i18next|hoist-non-react-statics)[\\/]/, priority: 100 },
            { name: "monaco", test: /node_modules[\\/](monaco-editor|@monaco-editor)[\\/]/, priority: 90 },
            { name: "recharts", test: /node_modules[\\/](recharts|d3-[^\\/]+)[\\/]/, priority: 80 },
            { name: "xlsx", test: /node_modules[\\/]xlsx[\\/]/, priority: 70 },
            { name: "table", test: /node_modules[\\/]@tanstack[\\/]/, priority: 60 },
            { name: "socket", test: /node_modules[\\/](socket\.io[^\\/]*|engine\.io[^\\/]*)[\\/]/, priority: 50 },
            { name: "markdown", test: /node_modules[\\/](react-markdown|remark[^\\/]*|micromark[^\\/]*|mdast[^\\/]*|unified|hast[^\\/]*)[\\/]/, priority: 40 },
            { name: "locales", test: /[\\/]src[\\/]locales[\\/]/, priority: 20 },
          ],
        },
      },
    },
  },
});
