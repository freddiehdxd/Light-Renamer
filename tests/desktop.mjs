import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { once } from "node:events";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { setTimeout as pause } from "node:timers/promises";
import { createServer } from "node:net";

const out = path.resolve("build", "desktop-checks");
fs.mkdirSync(out, { recursive: true });
const temp = fs.mkdtempSync(path.join(out, "session-"));
const prefs = path.join(temp, "LightRenamer");
const photos = path.join(temp, "Pictures", "Iceland");
fs.mkdirSync(photos, { recursive: true });
fs.mkdirSync(prefs);
const wallpapers = [
  "Screen/img100",
  "Screen/img101",
  "Screen/img102",
  "Screen/img103",
  "Screen/img104",
  "Screen/img105",
  "Wallpaper/ThemeA/img20",
  "Wallpaper/ThemeA/img21",
];
for (let i = 0; i < 8; i++) {
  const source = path.join(process.env.WINDIR, "Web", wallpapers[i] + ".jpg");
  fs.copyFileSync(
    fs.existsSync(source) ? source : "docs/images/batch-rename-windows.png",
    path.join(photos, i === 7 ? "Vik.jpg" : "IMG_048" + (i + 1) + ".jpg"),
  );
}
function json(name, data) {
  fs.writeFileSync(path.join(prefs, name), JSON.stringify(data));
}
json("methods.lrpreset", {
  version: 1,
  methods: [
    { method_type: "replace", params: { find: "IMG_", replace: "Iceland_" } },
    { method_type: "case", params: { case: "Lower" }, enabled: false },
    { method_type: "renumber", params: {}, enabled: false },
    { method_type: "add", params: { position: "Prefix" }, enabled: false },
  ],
});
json("appearance.json", { mode: "Light" });
const server = createServer().listen(0, "127.0.0.1");
await once(server, "listening");
const { port } = server.address();
server.close();
const exe = path.resolve("src-tauri/target/release/light-renamer.exe");
async function launch(paths, check) {
  const app = spawn(exe, paths, {
    windowsHide: true,
    env: {
      ...process.env,
      LOCALAPPDATA: temp,
      WEBVIEW2_USER_DATA_FOLDER: path.join(temp, "webview"),
      WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:
        "--remote-debugging-address=127.0.0.1 --remote-debugging-port=" + port,
    },
  });
  const exited = once(app, "exit");
  let browser;
  try {
    for (let i = 0; i < 100 && !browser; i++) {
      if (app.exitCode !== null)
        throw Error("Application exited " + app.exitCode);
      await pause(150);
      try {
        browser = await chromium.connectOverCDP("http://127.0.0.1:" + port, {
          timeout: 1500,
        });
      } catch {}
    }
    assert(browser, "Could not attach to the isolated WebView2 test instance");
    let page;
    for (let i = 0; i < 40 && !page; i++) {
      page = browser
        .contexts()[0]
        .pages()
        .find((p) => p.url().includes("tauri.localhost"));
      if (!page) await pause(100);
    }
    assert(page, "App window did not open");
    page.setDefaultTimeout(5000);
    page.on("pageerror", (e) => console.error(e.message));
    console.log("App window", page.url());
    try {
      await page.getByRole("heading", { name: "Live preview" }).waitFor();
      await check(page);
      await page.getByRole("button", { name: "Close", exact: true }).click();
      await Promise.race([exited, pause(3500)]);
      assert.equal(app.exitCode, 0);
    } catch (e) {
      console.log(
        await page
          .locator("body")
          .innerText()
          .catch(() => ""),
      );
      await page
        .screenshot({ path: path.join(out, "failure.png") })
        .catch(() => {});
      throw e;
    }
  } finally {
    await browser?.close().catch(() => {});
    if (app.exitCode === null) app.kill();
  }
}
await launch([photos], async (page) => {
  const btn = (name) => page.getByRole("button", { name, exact: true });
  const capture = (name) =>
    page.screenshot({ path: path.join(out, name + ".png") });
  await btn("Rename 7 files").waitFor();
  await page.locator(".row img").nth(7).waitFor();
  await capture("preview");
  const cdp = await page.context().newCDPSession(page);
  for (const [width, height, deviceScaleFactor] of [
    [970, 570, 1],
    [1280, 720, 1],
    [1366, 768, 1.25],
    [1440, 900, 1.5],
    [1536, 864, 1.75],
    [1920, 1080, 2],
    [2560, 1440, 1],
    [3840, 2160, 1],
    [1240, 774, 1],
  ]) {
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor,
      mobile: false,
    });
    await pause(150);
    const errors = await page.evaluate(() =>
      Array.from(
        document.querySelectorAll(
          "header,footer,.tools,.ruleHead,.choice,.title,main,.workspace,.grid,.status,.card",
        ),
      )
        .filter((el) => el.scrollWidth > el.clientWidth + 1)
        .map((el) => el.className || el.nodeName),
    );
    assert.deepEqual(
      errors,
      [],
      width + "x" + height + " has overflow: " + errors,
    );
    if (width === 970) await capture("minimum");
  }
  await capture("preview");
  await btn("Settings").click();
  await btn("Dark").click();
  await page.keyboard.press("Escape");
  await page.locator(".row").first().click();
  await page.keyboard.press("ArrowDown");
  await page.locator(".detail img").waitFor();
  await page.getByText("Saved", { exact: true }).waitFor();
  await capture("dark");
  await page.keyboard.press("Escape");
  await btn("Settings").click();
  await btn("Light").click();
  await page.keyboard.press("Escape");
  await page.getByLabel("Search files").fill("Vik");
  assert.equal(await page.locator(".row").count(), 1);
  await page.getByLabel("Search files").fill("");
  await btn("Filter preview").click();
  await page.locator(".popup button").filter({ hasText: "Ready" }).click();
  await page.keyboard.press("Escape");
  assert.equal(await page.locator(".row").count(), 7);
  await btn("Filter preview").click();
  await page.locator(".popup button").filter({ hasText: "All" }).click();
  await page.keyboard.press("Escape");
  await page.getByRole("switch").first().click();
  await btn("Rename 0 files").waitFor();
  await page.getByRole("switch").first().click();
  await btn("Rename 7 files").waitFor();
  await page.getByLabel("Find", { exact: true }).fill("other");
  await btn("Rename 0 files").waitFor();
  await page.getByLabel("Find", { exact: true }).fill("IMG_");
  await btn("Rename 7 files").click();
  await page.getByText("Renamed 7 items").waitFor();
  assert(fs.existsSync(path.join(photos, "Iceland_0481.jpg")));
  await btn("Undo").click();
  await page.getByRole("dialog").getByRole("button", { name: "Undo" }).click();
  await page.getByText("Restored 7 items").waitFor();
  assert(fs.existsSync(path.join(photos, "IMG_0481.jpg")));
  await page.locator(".row").first().click();
  await page.keyboard.press("Shift+ArrowDown");
  await page.keyboard.press("Delete");
  await btn("Rename 5 files").waitFor();
  assert.equal(fs.readdirSync(photos).length, 8);
  await btn("Preview actions").click();
  await btn("Clear list").click();
  await page.locator(".empty").waitFor();
  await pause(300);
  await capture("empty");
  await page.keyboard.press("Control+b");
  assert.equal(await page.locator("aside").count(), 0);
  await page.keyboard.press("Control+b");
  await page.locator(".caret").first().click();
  const handles = page.locator(".handle");
  const start = await handles.nth(1).boundingBox(),
    end = await handles.nth(2).boundingBox();
  await page.mouse.move(start.x + 8, start.y + 8);
  await page.mouse.down();
  await page.mouse.move(end.x + 8, end.y + end.height, { steps: 15 });
  await page.mouse.up();
  assert.match(await page.locator(".ruleName").nth(1).innerText(), /Numbering/);
  for (const name of [
    "New name",
    "Change case",
    "Numbering",
    "Add text",
    "Find & replace",
    "Remove text",
    "Trim",
  ]) {
    await btn("Add rule").click();
    await page
      .locator(".popup button")
      .filter({ hasText: name })
      .first()
      .click();
    await page.locator(".expanded .form").waitFor();
  }
  assert.equal(await page.locator(".card").count(), 11);
  await page.locator(".handle").last().click();
  await btn("Move up").click();
  await page.locator(".handle").last().click();
  await btn("Delete rule").click();
  await btn("Settings").click();
  await btn("Compact rows").click();
  await page.keyboard.press("Escape");
});
await launch([], async (page) => {
  assert.equal(await page.locator(".card").count(), 10);
  await page.getByRole("button", { name: "Settings" }).click();
  assert.equal(
    await page
      .getByRole("button", { name: "Compact rows" })
      .getAttribute("aria-pressed"),
    "true",
  );
  await page.keyboard.press("Escape");
});
fs.renameSync(
  path.join(prefs, "methods.lrpreset"),
  path.join(temp, "previous.lrpreset"),
);
fs.renameSync(
  path.join(prefs, "appearance.json"),
  path.join(temp, "previous.json"),
);
await launch([], async (page) => {
  await page.locator(".empty").waitFor();
  assert.equal(await page.locator(".card").count(), 4);
  assert.equal(await page.getByLabel("Find", { exact: true }).inputValue(), "");
  await page.screenshot({ path: path.join(out, "first-launch.png") });
});
console.log("Desktop checks passed. Captures in", out);
