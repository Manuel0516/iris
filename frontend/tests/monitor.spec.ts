import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await expect
    .poll(() =>
      page
        .locator(".feed")
        .evaluate(
          (el: HTMLCanvasElement) =>
            el.getContext("2d")!.getImageData(610, 224, 1, 1).data[3],
        ),
    )
    .toBe(255);
});

test("six appearances and independent image processing", async ({ page }) => {
  await page.getByLabel("Appearance").click();
  for (const theme of ["system", "light", "dark"]) {
    await page.getByText(theme, { exact: true }).click();
    for (const style of ["neon", "monochrome"]) {
      await page.getByText(style, { exact: true }).click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.locator("html")).toHaveAttribute(
        "data-visual-style",
        style,
      );
    }
  }
  await page.getByLabel("Close", { exact: true }).click();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("html")).toHaveAttribute(
    "data-visual-style",
    "monochrome",
  );
  const color = () =>
    page.locator(".feed").evaluate((el: HTMLCanvasElement) => {
      const p = el.getContext("2d")!.getImageData(320, 130, 1, 1).data;
      return Math.abs(p[0] - p[1]);
    });
  await expect.poll(color).toBeGreaterThan(10);
  await page.getByText("B&W").click();
  await expect.poll(color).toBe(0);
});
test("mobile drawer, grid and saved exposure", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 770 });
  await page.locator(".tools button").first().click();
  await expect(page.locator(".grid")).toBeVisible();
  await page.locator(".capture .mobile").click();
  await page.getByLabel("ISO").selectOption("800");
  await page.getByLabel("Save preset").click();
  await page.getByLabel("Preset name").fill("Studio");
  await page.getByText("Save", { exact: true }).click();
  await page.getByLabel("ISO").selectOption("400");
  await page.getByLabel("Dismiss").click();
  await page.locator("nav button").nth(1).click();
  await page.getByText("Apply").click();
  await page.locator(".capture .mobile").click();
  await expect(page.getByLabel("ISO")).toHaveValue("800");
  await page.getByLabel("Dismiss").click();
  await page.setViewportSize({ width: 844, height: 390 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    844,
  );
});
test("capture, shared recording and library", async ({ page, context }) => {
  const second = await context.newPage();
  await second.goto("/", { waitUntil: "domcontentloaded" });
  await page.locator(".capture button").nth(1).click();
  await expect(page.getByRole("status")).toContainText("Photo saved");
  await page.getByText("Record", { exact: true }).click();
  await expect(second.getByText("Stop", { exact: true })).toBeVisible();
  await expect(second.locator(".recording")).toContainText("00:01");
  await second.getByText("Stop", { exact: true }).click();
  await expect(second.getByRole("status")).toContainText("Recording saved");
  await page.locator("nav button").last().click();
  await expect(page.locator(".thumb")).toHaveCount(2);
  await page.locator(".thumb").first().click();
  const url = await page.getByText("Download MP4").getAttribute("href");
  const data = await (await page.request.get(url!)).body();
  expect(data.subarray(4, 8).toString()).toBe("ftyp");
});
test("virtual profiles, focus plane and LUT bypass", async ({ page }) => {
  await page.getByText("Colour", { exact: true }).click();
  await page.getByLabel("Picture profile").selectOption("PP8 · S-Log3 / Cine");
  await expect(page.getByLabel("Picture profile")).toHaveValue(
    "PP8 · S-Log3 / Cine",
  );
  const cube = "LUT_3D_SIZE 2\n" + "0 1 0\n".repeat(8);
  await page.locator("input[type=file]").setInputFiles({
    name: "green.cube",
    mimeType: "text/plain",
    buffer: Buffer.from(cube),
  });
  const pixel = () =>
    page
      .locator(".feed")
      .evaluate((el: HTMLCanvasElement) =>
        Array.from(el.getContext("2d")!.getImageData(310, 130, 1, 1).data),
      );
  await expect.poll(pixel).toEqual([0, 255, 0, 255]);
  await page.getByText("Bypass LUT").click();
  await expect.poll(pixel).not.toEqual([0, 255, 0, 255]);
  await page.locator(".sections").getByText("Focus").click();
  await page.getByLabel("AF area").selectOption("Spot M");
  await page.locator(".point").click({ position: { x: 50, y: 80 } });
  await expect
    .poll(
      async () =>
        (await (await page.request.get("/api/v1/camera/settings")).json())[
          "Target X"
        ],
    )
    .not.toBe("50");
});
test("browser microphone, stop and local MP4 metadata", async ({
  page,
  context,
}) => {
  // Headless CI has no sound devices. Feed the real AudioWorklet a known
  // stereo Web Audio stream instead of granting access to the machine mic.
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const ctx = new AudioContext();
      const osc = ctx.createOscillator(),
        gain = ctx.createGain();
      const dest = ctx.createMediaStreamDestination();
      gain.gain.value = 0.5;
      osc.connect(gain).connect(dest);
      osc.start();
      await ctx.resume();
      return dest.stream;
    };
    navigator.mediaDevices.enumerateDevices = async () => [];
  });
  await page.getByText("Audio", { exact: true }).click();
  await page.getByText("Start meters").click();
  await expect(page.locator(".stats").first()).toContainText("RMS");
  await expect(page.locator(".stats").first()).toContainText("-6.0 peak");
  await page.getByText("Stop metering").click();
  await expect(page.locator(".stats")).toHaveCount(0);
  const { execFileSync } = await import("node:child_process");
  const buffer = execFileSync("ffmpeg", [
    "-loglevel",
    "error",
    "-f",
    "lavfi",
    "-i",
    "anullsrc=r=48000:cl=stereo",
    "-t",
    "0.2",
    "-c:a",
    "aac",
    "-movflags",
    "frag_keyframe+empty_moov",
    "-f",
    "mp4",
    "pipe:1",
  ]);
  await page
    .locator("input[type=file]")
    .setInputFiles({ name: "test.mp4", mimeType: "video/mp4", buffer });
  await expect(page.locator(".audio")).toContainText("48000 Hz");
});
test("wireless selector hides virtual controls and sends a confirmed property", async ({
  page,
}) => {
  const status = await (await page.request.get("/api/v1/camera/status")).json();
  const remote = {
    mode: "offline",
    wifi: true,
    ble: true,
    card: true,
    device: {},
    fields: [] as object[],
  };
  await page.routeWebSocket("**/api/v1/ws", (ws) =>
    ws.send(JSON.stringify({ ...status, remote })),
  );
  await page.route("**/api/v1/remote/*", async (route) => {
    const action = route.request().url().split("/").pop();
    if (action === "wifi") {
      remote.mode = "wifi";
      remote.device = { model: "ZV-E10", controls: [0xd2c1] };
      remote.fields = [
        {
          Name: "ISO",
          Code: 0xd226,
          Raw: "100",
          Group: "Exposure",
          Values: { 100: "100", 400: "400" },
        },
      ];
    } else if (action === "set") {
      expect(route.request().postDataJSON()).toEqual({
        code: 0xd226,
        value: 400,
      });
      Object.assign(remote.fields[0], { Raw: "400" });
    }
    await route.fulfill({ json: remote });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByText("Connect Wi-Fi", { exact: true }).click();
  await expect(page.getByText("REC toggle")).toBeDisabled();
  await expect(page.getByText("AF", { exact: true })).toBeEnabled();
  await page.getByLabel(/ISO · D226/).selectOption("400");
  await expect(page.getByLabel(/ISO · D226/)).toHaveValue("400");
  await expect(page.getByText("Virtual camera")).toHaveCount(0);
});
