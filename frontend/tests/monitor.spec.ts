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
