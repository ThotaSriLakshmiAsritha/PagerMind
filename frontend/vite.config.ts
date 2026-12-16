import { defineConfig } from "vite";
export default defineConfig(({ mode }) => ({
  server: {
    host: process.env.VITE_HOST || "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api":
        process.env.VITE_API_TARGET ||
        (mode === "test" ? "http://127.0.0.1:8077" : "http://127.0.0.1:8000"),
    },
  },
}));
