<script lang="ts">
  import { onMount, tick } from "svelte";
  import { call, root, subscribe, type Settings, type Status } from "./api";
  import { render } from "./monitor";
  let camera = $state<Status | null>(null);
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
  let connected = $derived(!!camera?.connected);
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
      e.target instanceof HTMLSelectElement
    )
      return;
    if (e.key === "f") immersive = !immersive;
    if (e.key === "g") toggle("Grid");
    if (e.key === "c") run("capture");
    if (e.key === "r" && camera?.canRecord && !camera.busy) record();
  }
  onMount(() => {
    try {
      presets = JSON.parse(localStorage.getItem("iris-presets") || "[]");
    } catch {}
    const unsubscribe = subscribe((s) => {
      if (s?.error && s.error !== camera?.error) notice(s.error);
      if (page === "Library" && camera?.busy && s && !s.busy)
        navigate("Library");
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
        render(video, canvas, chart, tools, rgb, mono);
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
        {#each [["Monitor", ""], ["Presets", ""], ["Library", ""]] as [tab, icon]}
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
          {page === "Monitor" ? (camera?.name ?? "Virtual camera") : page}
        </h1>
        {#if page === "Monitor"}<span class={["status", { live: connected }]}>
            <b></b>{connected
              ? "Connected"
              : camera
                ? "Disconnected"
                : "Linking…"}
          </span>{/if}
      </div>
      {#if page === "Monitor" && camera}
        <div class="line telemetry">
          <span title="Simulated battery"><i></i> {camera.battery}%</span>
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
          disabled={!connected}
          onclick={() => show("Save preset")}
        >
          + Save current
        </button>
      {:else if page === "Library"}<button onclick={() => navigate("Library")}>
          <i></i> Refresh
        </button>{/if}
    </div>
  {/if}
  {#if page === "Monitor"}
    <div class={["layout", { wide: !panel || immersive }]}>
      <section class="card viewer">
        <div class="stage">
          {#if connected}
            {#key retry}
              <img
                hidden
                bind:this={video}
                src={root + "liveview?v=" + retry}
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
              aria-label="Virtual camera live view"
            ></canvas>
            {#if streamError}<span class="loading">
                Reconnecting live view…
              </span>{/if}
            {#if tools.includes("Grid")}<div class="grid"></div>{/if}
            {#if tools.includes("Centre")}<span class="centre">+</span>{/if}
            {#if !immersive || camera?.recording}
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
              {#if camera}<button onclick={() => run("camera/connect")}>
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
              disabled={!connected}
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
            <div class="settings">
              {#each Object.entries(camera.choices) as [key, values]}
                <label>
                  {key}<select
                    value={camera.settings[key]}
                    disabled={!connected || pending}
                    onchange={(e) =>
                      run("camera/settings", { [key]: e.currentTarget.value })}
                  >
                    {#each values as value}<option {value}>
                        {display(key, value)}
                      </option>{/each}
                  </select>
                </label>
              {/each}
            </div>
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
          {/if}
        </aside>
      {/if}
    </div>
  {:else if page === "Presets"}
    <p>Camera settings saved in this browser.</p>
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
              disabled={!connected}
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
      off the originals.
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
    <h3>Virtual camera</h3>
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
      Server library · JPEG and silent MP4. Recording stops at 5 minutes or low
      disk space. {camera && !camera.canRecord
        ? "Install FFmpeg to enable recording."
        : ""}
    </p>
    <h3>Shortcuts</h3>
    <p>C · Photo　 R · Record　 G · Grid　 F · Fullscreen</p>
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
