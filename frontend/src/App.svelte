<script lang="ts">
  import { onMount, tick } from "svelte";
  import { call, root, subscribe, type Settings, type Status } from "./api";
  import { render } from "./monitor";
  import { wireless, type Remote } from "./api";
  import Properties from "./Properties.svelte";
  import Originals from "./Originals.svelte";
  let remote = $state<Remote | null>(null),
    wireError = $state("");
  let camera = $state<Status | null>(null);
  let radio = $derived(!!remote);
  let wifi = $derived(!!camera && remote?.mode === "wifi");
  let controls = $derived(remote?.device.controls ?? []);
  async function send(op: string, body?: Record<string, number>) {
    if (pending) return;
    pending = true;
    wireError = "";
    try {
      remote = await wireless(op, body);
      if (op === "set") notice("Setting confirmed");
      if (["photo", "movie", "af"].includes(op))
        notice("Command sent · check camera status");
    } catch (e) {
      wireError = (e as Error).message;
    } finally {
      pending = false;
    }
  }
  import Audio from "./Audio.svelte";
  import { parseCube } from "./lut";
  import type { Aids } from "./monitor";
  let section = $state("Exposure"),
    cubeName = $state(""),
    aspect = $state("Off");
  let lut = $state.raw<Aids["cube"]>();
  let aids = $state<Aids>({
    amount: 100,
    bypass: false,
    threshold: 92,
    sensitivity: 6,
    zoom: 1,
    fx: 50,
    fy: 50,
  });
  const groups: Record<string, string[]> = {
    Exposure: ["Aperture", "Shutter", "ISO", "White balance", "EV", "Focus"],
    Focus: [
      "Focus",
      "AF area",
      "Focus plane",
      "Transition speed",
      "Shift sensitivity",
    ],
    Colour: [
      "Picture profile",
      "Saturation",
      "Contrast",
      "Black level",
      "Detail",
      "Tint",
    ],
  };
  const area = $derived(camera?.settings["AF area"] || "Wide");
  const movable = $derived(
    camera?.settings.Focus === "Auto" && !["Wide", "Centre"].includes(area),
  );
  const targetX = $derived(movable ? Number(camera?.settings["Target X"]) : 50);
  const targetY = $derived(
    movable
      ? Number(camera?.settings["Target Y"])
      : camera?.settings.Focus === "Manual"
        ? Number(camera.settings["Focus plane"])
        : 50,
  );
  const ratio = $derived(
    aspect === "Off"
      ? 1
      : +aspect.split(":")[0] / +aspect.split(":")[1] / (16 / 9),
  );
  const marker = $derived(
    (
      {
        "Spot S": 4,
        "Spot M": 8,
        "Spot L": 13,
        Zone: 30,
        Centre: 10,
      } as Record<string, number>
    )[area] || 0,
  );
  function point(e: MouseEvent) {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const x = (e.clientX - rect.x) / rect.width;
    run("camera/settings", {
      "Target X": String(
        Math.round((tools.includes("Mirror") ? 1 - x : x) * 100),
      ),
      "Target Y": String(
        Math.round(((e.clientY - rect.y) / rect.height) * 100),
      ),
    });
  }
  function enable(tool: string) {
    if (!tools.includes(tool)) toggle(tool);
  }
  async function loadCube(file?: File) {
    if (!file) return;
    try {
      if (file.size > 20 * 1024 * 1024) throw Error("LUT exceeds 20 MB");
      lut = parseCube(await file.text());
      cubeName = file.name;
      aids.bypass = false;
    } catch (e) {
      notice((e as Error).message);
    }
  }
  let page = $state("Monitor"),
    panel = $state(true),
    immersive = $state(false),
    drawer = $state(false);
  let tools: string[] = $state([]),
    rgb = $state(false),
    preview = $state(""),
    files: string[] = $state([]),
    message = $state(""),
    pending = $state(false);
  let dialog: HTMLDialogElement = $state()!,
    modal = $state(""),
    name = $state(""),
    video: HTMLImageElement = $state()!,
    canvas: HTMLCanvasElement = $state()!,
    chart: HTMLCanvasElement = $state()!;
  let timer: number,
    retry = $state(0),
    streamError = $state(false);
  let theme = $state(document.documentElement.dataset.theme!),
    style = $state(document.documentElement.dataset.visualStyle!);
  let presets: { name: string; settings: Settings }[] = $state([]);
  const units: Settings = { Aperture: "ƒ/", Shutter: "1/" };
  const assists = [
    ["Grid", ""],
    ["Centre", ""],
    ["Zebra", ""],
    ["Peaking", ""],
    ["Mirror", ""],
    ["B&W", ""],
  ];
  const pad = (n: number) => String(n).padStart(2, "0");
  let connected = $derived(radio ? wifi : !!camera?.connected);
  let time = $derived(camera?.elapsed ?? 0);
  let mono = $derived(style === "monochrome");
  function notice(text: string) {
    message = text;
    clearTimeout(timer);
    timer = window.setTimeout(() => (message = ""), 3300);
  }
  function appearance(mode: string, visual: string) {
    theme = mode;
    style = visual;
    Object.assign(document.documentElement.dataset, {
      theme,
      visualStyle: style,
    });
    try {
      localStorage.setItem("iris-appearance", theme);
      localStorage.setItem("iris-visual", style);
    } catch {
      notice("Appearance saved for this session only");
    }
  }
  function toggle(label: string) {
    tools = tools.includes(label)
      ? tools.filter((x) => x !== label)
      : [...tools, label];
  }
  function display(key: string, v: string) {
    return (units[key] || "") + v + (key === "White balance" ? " K" : "");
  }
  async function navigate(tab: string) {
    page = tab;
    drawer = false;
    immersive = false;
    if (tab === "Library") {
      try {
        files = await call<string[]>("library");
      } catch {
        notice("Could not load library");
      }
    }
  }
  async function run(path: string, changes?: Settings) {
    if (pending) return false;
    pending = true;
    try {
      if (path === "capture") {
        await call(path, "POST");
        notice("Photo saved to Library");
      } else {
        camera = await call<Status>(path, changes ? "PATCH" : "POST", changes);
        if (camera.error) notice(camera.error);
        else if (path === "record/stop") notice("Recording saved to Library");
      }
      return true;
    } catch (e) {
      notice((e as Error).message);
      return false;
    } finally {
      pending = false;
    }
  }
  function record() {
    run(camera?.recording ? "record/stop" : "record/start");
  }
  function show(kind: string) {
    modal = kind;
    dialog.showModal();
    tick().then(() => dialog.querySelector("input")?.focus());
  }
  function store(next: typeof presets) {
    try {
      localStorage.setItem("iris-presets", JSON.stringify(next));
      presets = next;
      return true;
    } catch {
      notice("Cannot save to local storage");
      return false;
    }
  }
  function save() {
    if (!camera || !name.trim()) return;
    if (
      store([
        { name: name.trim(), settings: camera.settings },
        ...presets.filter((p) => p.name !== name.trim()),
      ])
    ) {
      dialog.close();
      notice("Preset saved");
      name = "";
    }
  }
  function keys(e: KeyboardEvent) {
    if (e.key === "Escape") {
      drawer = false;
      immersive = false;
      return;
    }
    if (
      dialog.open ||
      page !== "Monitor" ||
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      e.repeat ||
      !connected ||
      e.target instanceof HTMLInputElement ||
      e.target instanceof HTMLSelectElement
    )
      return;
    if (e.key === "f") immersive = !immersive;
    if (e.key === "g") toggle("Grid");
    if (radio) return;
    if (e.key === "c") run("capture");
    if (e.key === "r" && camera?.canRecord && !camera.busy) record();
  }
  onMount(() => {
    try {
      presets = JSON.parse(localStorage.getItem("iris-presets") || "[]");
    } catch {}
    const unsubscribe = subscribe((s) => {
      if (!s && remote)
        remote = {
          ...remote,
          mode: "offline",
          device: {},
          fields: [],
          error: "Lost contact with Iris. Reconnecting…",
        };
      if (s?.error && s.error !== camera?.error) notice(s.error);
      if (page === "Library" && camera?.busy && s && !s.busy)
        navigate("Library");
      if (!remote && s?.remote) section = "Camera";
      if (s?.remote !== undefined) remote = s.remote;
      camera = s;
    });
    const draw = setInterval(() => {
      if (
        video &&
        canvas &&
        connected &&
        page === "Monitor" &&
        !document.hidden
      )
        render(video, canvas, chart, tools, rgb, mono, {
          ...aids,
          cube: lut,
          fx: targetX,
          fy: targetY,
        });
    }, 1000 / 12);
    const recover = setInterval(() => {
      if (streamError && connected) {
        retry++;
        streamError = false;
      }
    }, 2500);
    return () => {
      unsubscribe();
      clearInterval(draw);
      clearInterval(recover);
      clearTimeout(timer);
    };
  });
</script>

<svelte:window onkeydown={keys} />
{#if !immersive}
  <header>
    <div class="wrap bar">
      <button class="brand plain" onclick={() => navigate("Monitor")}>
        <img
          src={mono ? "/planet-mono.png" : "/planet.png"}
          width="44"
          alt=""
        />Iris
      </button>
      <nav>
        {#each [["Monitor", ""], ["Presets", ""], ["Originals", ""], ["Library", ""]] as [tab, icon]}
          <button
            class={[{ selected: page === tab }]}
            onclick={() => navigate(tab)}
          >
            <i>{icon}</i>{tab}
          </button>
        {/each}
      </nav>
      <div class="actions">
        <button
          class="plain"
          aria-label="Appearance"
          title="Appearance"
          onclick={() => show("Appearance")}
        >
          <i>{theme === "dark" ? "" : theme === "light" ? "" : ""}</i>
        </button>
        <button
          class="plain"
          aria-label="Settings"
          title="Settings"
          onclick={() => show("Settings")}
        >
          <i></i>
        </button>
      </div>
    </div>
  </header>
{/if}
<main class={["wrap", { immersive: immersive }]}>
  {#if !immersive}
    <div class="title">
      <div class="line">
        <h1>
          {page === "Monitor"
            ? radio
              ? "Sony ZV-E10"
              : (camera?.name ?? "Virtual camera")
            : page}
        </h1>
        {#if page === "Monitor"}<span class={["status", { live: connected }]}>
            <b></b>{connected ||
            remote?.mode === "card" ||
            remote?.mode === "ble"
              ? "Connected"
              : camera
                ? "Disconnected"
                : "Linking…"}
          </span>{/if}
      </div>
      {#if page === "Monitor" && camera}
        <div class="line telemetry">
          {#if !radio}<span title="Simulated battery">
              <i></i>
              {camera.battery}%
            </span>{/if}
          <span title="Free space on server">
            <i></i>
            {(camera.free / 1e9).toFixed(1)} GB
          </span>
          <button
            class={["plain desktop", { enabled: panel }]}
            title="Toggle controls"
            aria-label="Toggle controls"
            aria-pressed={panel}
            onclick={() => (panel = !panel)}
          >
            <i></i>
          </button>
        </div>
      {:else if page === "Presets"}<button
          disabled={!connected || radio}
          onclick={() => show("Save preset")}
        >
          + Save current
        </button>
      {:else if page === "Library"}<button onclick={() => navigate("Library")}>
          <i></i> Refresh
        </button>{/if}
    </div>
  {/if}
  {#if remote && page === "Monitor" && !immersive}
    <div class="radio card">
      <span>
        {remote.mode === "offline"
          ? "Choose a wireless connection"
          : remote.device.model + " · " + remote.mode.toUpperCase()}
      </span>
      {#if remote.mode === "offline"}
        {#if remote.wifi}<button
            disabled={pending}
            onclick={() => send("wifi")}
          >
            Connect Wi-Fi
          </button>{/if}
        {#if remote.ble}<button disabled={pending} onclick={() => send("ble")}>
            Connect Bluetooth
          </button>{/if}
      {:else}<button
          disabled={pending || remote.busy}
          onclick={() => send("disconnect")}
        >
          Disconnect
        </button>{/if}
    </div>
  {/if}
  {#if wireError || remote?.error}<p class="problem" role="alert">
      {wireError || remote?.error}
    </p>{/if}
  {#if page === "Monitor"}
    <div class={["layout", { wide: !panel || immersive }]}>
      <section class="card viewer">
        <div class="stage">
          {#if connected}
            {#key retry}
              <img
                hidden
                bind:this={video}
                src={root +
                  (wifi ? "remote/liveview?v=" : "liveview?v=") +
                  retry}
                alt=""
                onerror={() => (streamError = true)}
                onload={() => (streamError = false)}
              />
            {/key}
            <canvas
              class="feed"
              width="960"
              height="540"
              bind:this={canvas}
              aria-label="Camera live view"
            ></canvas>
            {#if aspect !== "Off"}
              <div
                class="safe"
                style:width={Math.min(1, ratio) * 100 + "%"}
                style:height={Math.min(1, 1 / ratio) * 100 + "%"}
              ></div>
            {/if}
            {#if camera?.settings.Focus === "Auto" && marker && aids.zoom === 1}
              {#if movable}
                <button
                  aria-label="Set focus point"
                  class="point"
                  onclick={point}
                ></button>
              {/if}
              <div
                class="marker"
                style:width={marker + "%"}
                style:left={(tools.includes("Mirror")
                  ? 100 - targetX
                  : targetX) + "%"}
                style:top={targetY + "%"}
              ></div>
            {/if}
            {#if aids.zoom > 1 || (!aids.bypass && lut)}
              <span class="aid-tag">
                {aids.zoom > 1 ? aids.zoom + "× " : ""}{!aids.bypass && lut
                  ? "LUT"
                  : ""}
              </span>
            {/if}
            {#if remote?.previewError}<span class="loading">
                {remote.previewError}
              </span>{:else if streamError}<span class="loading">
                Reconnecting live view…
              </span>{/if}
            {#if tools.includes("Grid")}<div class="grid"></div>{/if}
            {#if tools.includes("Centre")}<span class="centre">+</span>{/if}
            {#if radio}
              {#if !immersive}<div class="osd">
                  <span>Wi-Fi · Preview</span>
                  {#each remote?.fields.filter((f) => f.Code === 0xd21d) ?? [] as field}<span>
                      Movie state · {field.Display}
                    </span>{/each}
                </div>{/if}
            {:else if !immersive || camera?.recording}
              <div class="osd">
                <span class={[{ recording: !!camera?.recording }]}>
                  {camera?.recording ? "● REC" : "● LIVE"}
                  {pad(Math.floor(time / 60))}:{pad(time % 60)}
                </span>{#if !immersive}<span>
                    960×540 · {camera?.fps} fps
                  </span>{/if}
              </div>
            {/if}
          {:else}
            <div class="loading">
              {#if remote}{remote.mode === "ble"
                  ? "Bluetooth · buttons only"
                  : remote.mode === "card"
                    ? "Open Originals to import files"
                    : "Connect to PC Remote for live view"}
              {:else if camera}<button onclick={() => run("camera/connect")}>
                  Connect virtual camera
                </button>{:else}Connecting to Iris…{/if}
            </div>
          {/if}
          <button
            class="expand"
            aria-label={immersive ? "Exit fullscreen" : "Fullscreen"}
            title="Fullscreen (F)"
            onclick={() => (immersive = !immersive)}
          >
            <i>{immersive ? "" : ""}</i>
          </button>
        </div>
        <div class="tools">
          {#each assists as [label, icon]}
            <button
              aria-pressed={tools.includes(label)}
              class={["plain", { enabled: tools.includes(label) }]}
              onclick={() => toggle(label)}
            >
              <i>{icon}</i>{label}
            </button>
          {/each}
        </div>
        <div class="capture">
          <button class="mobile" onclick={() => (drawer = true)}>
            <i></i> Controls
          </button>
          {#if remote}
            <button
              disabled={pending || !controls.includes(0xd2c1)}
              onclick={() => send("af")}
            >
              AF
            </button>
            <button
              disabled={pending || !controls.includes(0xd2c2)}
              onclick={() => send("photo")}
            >
              Photo
            </button>
            <button
              disabled={pending || !controls.includes(0xd2c8)}
              onclick={() => send("movie")}
            >
              REC toggle
            </button>
          {:else}
            <button
              disabled={!connected || pending}
              onclick={() => run("capture")}
              title="Take photo (C)"
            >
              <i></i> Photo
            </button>
            <button
              class={["primary", { stop: !!camera?.recording }]}
              disabled={!connected ||
                pending ||
                camera?.busy ||
                !camera?.canRecord}
              onclick={record}
              title={camera?.canRecord
                ? "Record (R) · 5 minute clip limit"
                : "FFmpeg required"}
            >
              <b></b>{camera?.busy
                ? "Saving…"
                : camera?.recording
                  ? "Stop"
                  : "Record"}
            </button>
          {/if}
        </div>
      </section>
      {#if (panel || drawer) && !immersive}
        {#if drawer}<button
            class="scrim"
            aria-label="Close controls"
            onclick={() => (drawer = false)}
          ></button>{/if}
        <aside class={["card", { drawer: drawer }]}>
          <div class="row">
            <h2>Camera controls</h2>
            <button
              class="plain"
              aria-label="Save preset"
              title="Save preset"
              disabled={!connected || radio}
              onclick={() => show("Save preset")}
            >
              <i></i>
            </button>
            <button
              class="plain mobile"
              aria-label="Dismiss"
              onclick={() => (drawer = false)}
            >
              <i></i>
            </button>
          </div>
          {#if camera}
            <div class="seg sections">
              {#each radio ? ["Camera", "Colour", "Aids", "Audio"] : ["Exposure", "Focus", "Colour", "Aids", "Audio"] as tab}
                <button
                  class={{ enabled: section === tab }}
                  aria-pressed={section === tab}
                  onclick={() => (section = tab)}
                >
                  {tab}
                </button>
              {/each}
            </div>
            {#if section === "Audio"}
              <Audio />
            {:else}
              {#if section === "Camera" && remote}
                {#if remote.mode === "ble"}
                  <p>
                    Bluetooth button pulses · lens support varies. Set manual
                    focus on the camera to use near/far.
                  </p>
                  <div class="settings">
                    {#each [["near", "Focus near"], ["far", "Focus far"], ["wide", "Zoom out"], ["tele", "Zoom in"]] as [op, title]}
                      <button disabled={pending} onclick={() => send(op)}>
                        {title}
                      </button>
                    {/each}
                  </div>
                {:else if wifi}<Properties
                    {remote}
                    {send}
                    {pending}
                  />{:else}<p>
                    Connect Wi-Fi to query settings. Bluetooth supports button
                    commands only.
                  </p>{/if}
              {:else if section === "Focus"}
                <p>
                  Virtual depth follows frame height. Select a spot or zone and
                  tap the image to move focus.
                </p>
              {:else if section === "Colour"}
                {#if radio}<p>
                    Use Camera for any reported profile setting. LUTs affect
                    this viewer only.
                  </p>{:else}<p>
                    Simulated profiles affect virtual captures. These looks
                    approximate contrast and saturation only.
                  </p>{/if}
              {/if}
              {#if !radio && section !== "Aids" && groups[section]}
                <div class="settings">
                  {#each groups[section] as key}
                    {#if camera.choices[key] && (key !== "Focus plane" || camera.settings.Focus === "Manual") && (!["AF area", "Transition speed", "Shift sensitivity"].includes(key) || camera.settings.Focus === "Auto")}
                      <label
                        class={{
                          span:
                            key === "Picture profile" || key === "Focus plane",
                        }}
                      >
                        {key}
                        {#if key === "Focus plane"}
                          · {camera.settings[key]}%<input
                            type="range"
                            min="0"
                            max="100"
                            value={camera.settings[key]}
                            onchange={(e) =>
                              run("camera/settings", {
                                [key]: e.currentTarget.value,
                              })}
                          />
                        {:else}
                          <select
                            value={camera.settings[key]}
                            disabled={!connected || pending}
                            onchange={(e) =>
                              run("camera/settings", {
                                [key]: e.currentTarget.value,
                              })}
                          >
                            {#each camera.choices[key] as value}<option {value}>
                                {display(key, value)}
                              </option>{/each}
                          </select>
                        {/if}
                      </label>
                    {/if}
                  {/each}
                </div>
              {/if}
              {#if section === "Colour"}
                <div class="extras-panel">
                  <label>
                    Monitor LUT · preview only<input
                      type="file"
                      accept=".cube"
                      onchange={(e) => loadCube(e.currentTarget.files?.[0])}
                    />
                  </label>
                  {#if cubeName}
                    <p>{cubeName}</p>
                    <label>
                      Strength · {aids.amount}%<input
                        type="range"
                        min="0"
                        max="100"
                        bind:value={aids.amount}
                      />
                    </label>
                    <div class="line">
                      <button
                        class={{ enabled: aids.bypass }}
                        onclick={() => (aids.bypass = !aids.bypass)}
                      >
                        {aids.bypass ? "Enable LUT" : "Bypass LUT"}
                      </button>
                      <button
                        onclick={() => {
                          lut = undefined;
                          cubeName = "";
                        }}
                      >
                        Clear
                      </button>
                    </div>
                  {/if}
                </div>
              {:else if section === "Focus" || section === "Aids"}
                <div class="extras-panel">
                  <label>
                    Focus magnifier<select bind:value={aids.zoom}>
                      {#each [1, 2, 4, 8] as n}<option value={n}>
                          {n}×
                        </option>{/each}
                    </select>
                  </label>
                  <label>
                    Peaking sensitivity · {aids.sensitivity}<input
                      type="range"
                      min="1"
                      max="10"
                      bind:value={aids.sensitivity}
                      oninput={() => enable("Peaking")}
                    />
                  </label>
                  {#if section === "Aids"}
                    <label>
                      Zebra threshold · {aids.threshold}%<input
                        type="range"
                        min="50"
                        max="100"
                        bind:value={aids.threshold}
                        oninput={() => enable("Zebra")}
                      />
                    </label>
                    <label>
                      Framing guide<select bind:value={aspect}>
                        {#each ["Off", "2.39:1", "1.85:1", "4:3", "1:1", "9:16"] as a}<option>
                            {a}
                          </option>{/each}
                      </select>
                    </label>
                    <p>
                      Histogram and zebra use the visible crop before LUT and
                      B&amp;W.
                    </p>
                  {:else}
                    <p>
                      Speed 1–7 controls the simulated focus pull. Sensitivity
                      1–5 reduces delay as it increases.
                    </p>
                  {/if}
                </div>
              {/if}
              <div class="hist">
                <div class="row">
                  <h2>Histogram</h2>
                  <div class="seg">
                    {#each ["Luma", "RGB"] as mode}<button
                        class={[{ enabled: rgb === (mode === "RGB") }]}
                        onclick={() => (rgb = mode === "RGB")}
                      >
                        {mode}
                      </button>{/each}
                  </div>
                </div>
                {#if connected}<canvas
                    bind:this={chart}
                    width="560"
                    height="160"
                    aria-label="Live histogram"
                  ></canvas>{:else}<p>Camera offline</p>{/if}
              </div>
            {/if}{/if}
        </aside>
      {/if}
    </div>
  {:else if page === "Originals"}
    <Originals {remote} {send} {pending} />
  {:else if page === "Presets"}
    <p>
      Virtual camera settings saved in this browser. {radio
        ? "Applying virtual presets to physical hardware is disabled."
        : ""}
    </p>
    <div class="tiles">
      {#each presets as p, index}
        <section class="card item">
          <h2>{p.name}</h2>
          <p>
            {Object.entries(p.settings)
              .map(([k, v]) => k + " " + display(k, v))
              .join(" · ")}
          </p>
          <div class="line">
            <button
              disabled={!connected || radio}
              onclick={async () => {
                if (await run("camera/settings", p.settings))
                  navigate("Monitor");
              }}
            >
              Apply
            </button>
            <button
              onclick={() => store(presets.filter((_, i) => i !== index))}
            >
              Remove
            </button>
          </div>
        </section>
      {:else}<p>
          No presets yet. Set the exposure in Monitor, then save your first
          preset.
        </p>{/each}
    </div>
  {:else}
    <p>
      Photos and silent clips saved on the Iris server. Preview overlays stay
      off these virtual captures. Use Originals for SD card files.
    </p>
    <div class="tiles">
      {#each files as file}
        <button
          class="card thumb"
          onclick={() => {
            preview = file;
            show("Preview");
          }}
        >
          {#if file.endsWith(".jpg")}<img
              loading="lazy"
              src={root + "library/" + file}
              alt="Captured frame"
            />{:else}<i></i>{/if}
          {file.slice(5, 13)} · {file.slice(14, 20)} UTC · {file
            .slice(-3)
            .toUpperCase()}
        </button>
      {:else}<p>Take a photo or record a clip to see it here.</p>{/each}
    </div>
  {/if}
</main>
<dialog bind:this={dialog} onclose={() => (modal = "")}>
  <div class="row">
    <h2>{modal}</h2>
    <button class="plain" aria-label="Close" onclick={() => dialog.close()}>
      <i></i>
    </button>
  </div>
  {#if modal === "Appearance"}
    {#each [["Theme", "dark", "light", "system"], ["Visual style", "neon", "monochrome"]] as [label, ...choices]}
      <p>{label}</p>
      <div class="seg choice">
        {#each choices as item}
          <button
            class={[{ enabled: (label === "Theme" ? theme : style) === item }]}
            onclick={() =>
              label === "Theme"
                ? appearance(item, style)
                : appearance(theme, item)}
          >
            {item}
          </button>
        {/each}
      </div>
    {/each}
  {:else if modal === "Save preset"}
    <form
      onsubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <input
        aria-label="Preset name"
        type="text"
        placeholder="Preset name"
        required
        maxlength="45"
        bind:value={name}
      />
      <button class="primary" disabled={!name.trim() || !connected}>
        {presets.some((p) => p.name === name.trim()) ? "Replace" : "Save"}
      </button>
    </form>
  {:else if modal === "Settings"}
    {#if radio}<h3>Sony wireless</h3>
      <p>
        Only reported camera settings can be changed. Unknown codes remain
        read-only. Movie is a toggle. Confirm recording on the body. Use the
        Originals tab for full-resolution imports.
      </p>
    {:else}<h3>Virtual camera</h3>
      <p>
        {camera?.source} · 960×540 at up to 12 fps. Exposure, focus and battery are
        simulated. No physical camera is connected.
      </p>
      <button
        disabled={!camera || !!camera.recording || camera.busy}
        onclick={async () => {
          if (await run(connected ? "camera/disconnect" : "camera/connect"))
            dialog.close();
        }}
      >
        {connected ? "Disconnect" : "Connect"}
      </button>
      <h3>Storage</h3>
      <p>
        Server library · JPEG and silent MP4. Recording stops at 5 minutes or
        low disk space. {camera && !camera.canRecord
          ? "Install FFmpeg to enable recording."
          : ""}
      </p>
    {/if}
    <h3>Shortcuts</h3>
    <p>{radio ? "" : "C · Photo　 R · Record　 "}G · Grid　 F · Fullscreen</p>
  {:else if modal === "Preview"}
    {#if preview.endsWith(".jpg")}<img
        class="media"
        src={root + "library/" + preview}
        alt="Captured frame"
      />{:else}<video
        class="media"
        controls
        muted
        src={root + "library/" + preview}
      ></video>{/if}
    <a href={root + "library/" + preview} download={preview}>
      Download {preview.slice(-3).toUpperCase()}
    </a>
  {/if}
  {#if message}<small>{message}</small>{/if}
</dialog>
{#if message && !modal}<div role="status" class="toast">{message}</div>{/if}
