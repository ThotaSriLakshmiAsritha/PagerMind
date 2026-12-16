import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";

const python =
  process.platform === "win32"
    ? ".venv\\Scripts\\python.exe"
    : ".venv/bin/python";

export default defineConfig({
  use: { channel: "chrome", baseURL: "http://127.0.0.1:5187" },
  webServer: [
    {
      cwd: "..",
      command: `${python} -m backend.tests.demo_server`,
      url: "http://127.0.0.1:8077/api/alerts",
      env: {
        HINDSIGHT_BANK_ID: "pagermind-browser-" + randomUUID().slice(0, 12),
      },
    },
    {
      command: "npm run dev -- --mode test --port 5187",
      url: "http://127.0.0.1:5187",
    },
  ],
});
