import { defineConfig } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 20000,
  use: {
    baseURL: "http://127.0.0.1:8063",
    launchOptions: {
      args: ["--use-fake-device-for-media-stream"],
      executablePath: process.env.CHROMIUM,
    },
  },
  webServer: {
    command: "cd ../backend && python -m uvicorn iris.main:app --port 8063",
    url: "http://127.0.0.1:8063/api/v1/camera/status",
    env: { IRIS_DATA: mkdtempSync(join(tmpdir(), "iris-test-")) },
  },
});
