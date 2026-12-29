<script lang="ts">
  import { onDestroy } from "svelte";
  import { inspect } from "./inspect";
  type Level = { peak: number; rms: number };
  let levels = $state<Level[]>([]),
    maxima = $state<number[]>([]);
  let inputs = $state<MediaDeviceInfo[]>([]),
    device = $state(""),
    label = $state(""),
    details = $state("");
  let active = $state(false),
    busy = $state(false),
    error = $state(""),
    inspection = $state<string[]>([]);
  let stream: MediaStream | undefined,
    context: AudioContext | undefined,
    node: AudioWorkletNode | undefined;
  let version = 0,
    selection = 0;
  const format = (v: number) => (Number.isFinite(v) ? v.toFixed(1) : "−∞");
  function stop() {
    version++;
    stream?.getTracks().forEach((t) => t.stop());
    if (node) {
      node.port.onmessage = null;
      node.disconnect();
    }
    context?.close();
    stream = undefined;
    context = undefined;
    node = undefined;
    levels = [];
    maxima = [];
    active = false;
    busy = false;
  }
  onDestroy(stop);
  async function start() {
    stop();
    const current = version;
    error = "";
    if (!navigator.mediaDevices?.getUserMedia) {
      error = "Open Iris on localhost or HTTPS for microphone access.";
      return;
    }
    busy = true;
    try {
      const ctx = (context = new AudioContext());
      await ctx.resume();
      if (version !== current) return;
      const source = await navigator.mediaDevices.getUserMedia({
        audio: {
          deviceId: device ? { exact: device } : undefined,
          channelCount: { ideal: 2 },
          echoCancellation: false,
          autoGainControl: false,
          noiseSuppression: false,
        },
      });
      if (current !== version) {
        source.getTracks().forEach((t) => t.stop());
        return;
      }
      stream = source;
      const track = source.getAudioTracks()[0];
      track.onended = () => {
        if (current === version) {
          stop();
          error = "Input disconnected.";
        }
      };
      const settings = track.getSettings();
      inputs = (await navigator.mediaDevices.enumerateDevices()).filter(
        (d) => d.kind === "audioinput" && d.deviceId,
      );
      if (current !== version) return;
      label = track.label || "Default input";
      details = [
        settings.sampleRate ? settings.sampleRate + " Hz input" : "",
        settings.sampleSize ? settings.sampleSize + " bit input" : "",
        ctx.sampleRate + " Hz meter",
      ]
        .filter(Boolean)
        .join(" · ");
      await ctx.audioWorklet.addModule("/meter.js");
      if (current !== version) return;
      node = new AudioWorkletNode(ctx, "iris-meter");
      node.port.onmessage = (e: MessageEvent<Level[]>) => {
        levels = e.data;
        maxima = levels.map(({ peak }, i) =>
          Math.max(peak, maxima[i] ?? -Infinity),
        );
      };
      ctx
        .createMediaStreamSource(source)
        .connect(node)
        .connect(ctx.destination);
      active = true;
      busy = false;
    } catch (e) {
      if (current !== version) return;
      stop();
      error = (e as Error).message || "Cannot open audio input.";
    }
  }
  async function read(file?: File) {
    const id = ++selection;
    if (!file) {
      inspection = [];
      return;
    }
    inspection = ["Reading local file…"];
    try {
      const tracks = await inspect(file);
      if (id === selection)
        inspection = tracks.length ? tracks : ["No audio track in this file."];
    } catch {
      if (id === selection)
        inspection = ["Could not read the file. Try a complete MP4 or MOV."];
    }
  }
</script>

<div class="audio">
  <p>
    Local input only. Audio stays in this browser and is excluded from Iris
    recordings.
  </p>
  <label>
    Input on this device
    <select
      bind:value={device}
      disabled={busy}
      onchange={() => {
        if (active) stop();
      }}
    >
      <option value="">System default</option>
      {#each inputs as input}<option value={input.deviceId}>
          {input.label || "Audio input"}
        </option>{/each}
    </select>
  </label>
  <button
    class={["listen", { primary: !active }]}
    onclick={() => (busy || active ? stop() : start())}
  >
    {busy ? "Cancel" : active ? "Stop metering" : "Start meters"}
  </button>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if active}
    <strong>{label}</strong>
    <p>{details}</p>
    {#each levels as level, i}
      <div class="stats">
        <strong>{levels.length === 1 ? "Mono" : i === 0 ? "L" : "R"}</strong>
        {format(level.peak)} peak · {format(level.rms)} RMS
      </div>
      <div class="rail">
        <span
          style:width={Math.max(
            0,
            Math.min(100, ((60 + level.peak) * 100) / 60),
          ) + "%"}
        ></span>
      </div>
    {/each}
    <div class="scale">
      <span>−60</span><span>−36</span><span>−12</span><span>0 dBFS</span>
    </div>
    <button onclick={() => (maxima = [])}>Reset peak hold</button>
    <p>
      Max {maxima.map(format).join(" / ")} dBFS {maxima.some((x) => x >= -0.1)
        ? "· Near full scale"
        : ""}
    </p>
  {/if}
  <details open>
    <summary>DJI Mic Mini</summary>
    <p>
      Receiver modes · Mono, Stereo, Mono with a −6 dB safety track. Low cut off
      · 20 Hz–20 kHz. On · 100 Hz–20 kHz.
    </p>
    <p>
      The 3.5 mm cable feeds the Sony. Use its audio display for camera levels.
      Battery, gain and noise cancellation are not read here. For browser
      meters, connect an audio input to this device and verify its name above.
    </p>
  </details>
  <details open>
    <summary>Inspect original audio</summary>
    <label>
      Camera clip · stays on device<input
        type="file"
        accept=".mp4,.mov,.m4a"
        onchange={(e) => read(e.currentTarget.files?.[0])}
      />
    </label>
    {#each inspection as row}<p>{row}</p>{/each}
  </details>
</div>

<style>
  .audio {
    display: grid;
    gap: 12px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .audio > * {
    min-width: 0;
  }
  .audio p {
    font-size: 0.8rem;
  }
  .stats,
  .scale {
    font: 12px var(--mono);
  }
  .scale {
    display: flex;
    justify-content: space-between;
    color: var(--muted);
  }
  .rail {
    background: var(--raised);
    border-radius: 4px;
    overflow: hidden;
    height: 10px;
  }
  .rail span {
    height: 100%;
    display: block;
    background: var(--active);
  }
  details {
    border-top: 1px solid var(--line);
    padding-top: 12px;
  }
  summary {
    cursor: pointer;
    font-size: 0.93rem;
    font-weight: 600;
  }
  details p,
  details label {
    display: block;
    margin-top: 8px;
  }
  input[type="file"] {
    padding: 6px 0;
    font-size: 12px;
    height: auto;
  }
</style>
