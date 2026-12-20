import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  build: {
    outDir: "../web/dist",
    emptyOutDir: true,
    assetsDir: "assets",
  },
  server: {
    port: 5173,
    proxy: {
      "/sessions": "http://127.0.0.1:18924",
      "/voicebanks": "http://127.0.0.1:18924",
      "/fx-presets": "http://127.0.0.1:18924",
      "/styles": "http://127.0.0.1:18924",
      "/health": "http://127.0.0.1:18924",
      "/files": "http://127.0.0.1:18924",
      "/ai": "http://127.0.0.1:18924",
      "/ws": {
        target: "ws://127.0.0.1:18924",
        ws: true,
      },
    },
  },
});
