import { defineConfig } from "vite";
export default defineConfig(({ mode }) => ({
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api":
        mode === "test" ? "http://127.0.0.1:8077" : "http://127.0.0.1:8000",
    },
  },
}));
