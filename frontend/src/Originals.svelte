<script lang="ts">
  import { root, type Remote } from "./api";
  import { sha256 } from "@noble/hashes/sha2.js";
  import { bytesToHex } from "@noble/hashes/utils.js";
  let {
    remote,
    send,
    pending,
  }: {
    remote: Remote | null;
    send: (op: string) => Promise<void>;
    pending: boolean;
  } = $props();
  type Item = { name: string; date: string; size: number; handle: number };
  let files = $state<Item[]>([]),
    selected = $state<number[]>([]),
    busy = $state(false),
    feedback = $state(""),
    progress = $state("");
  const supportsFolder = typeof window.showDirectoryPicker === "function";
  async function list() {
    files = [];
    selected = [];
    busy = true;
    feedback = "Reading the camera card…";
    try {
      const res = await fetch(root + "originals");
      const result = await res.json();
      if (!res.ok) throw Error(result.detail);
      files = result;
      feedback = files.length + " originals on the card";
    } catch (e) {
      feedback = String(e);
    } finally {
      busy = false;
    }
  }
  function validName(name: string) {
    if (!name || name === "." || name === ".." || /[\\/:*?"<>|]/.test(name))
      throw Error("Unsupported filename");
    return name;
  }
  async function copy(dir: FileSystemDirectoryHandle, item: Item) {
    const name = validName(item.name);
    try {
      await dir.getFileHandle(name);
      throw Error(name + " already exists. Choose a new folder.");
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "NotFoundError")) throw e;
    }
    const target = await dir.getFileHandle(name, { create: true });
    if ((await target.getFile()).size !== 0) throw Error("Destination changed");
    const stream = await target.createWritable();
    const res = await fetch(root + "originals/" + item.handle).catch(
      async (e) => {
        await stream.abort();
        throw e;
      },
    );
    if (!res.ok || !res.body) {
      await stream.abort();
      throw Error("Card unavailable. Refresh and retry.");
    }
    const token = res.headers.get("X-Iris-Transfer");
    const reader = res.body.getReader();

    let amount = 0;

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        await stream.write(value);
        amount += value.length;
        progress = name + " · " + Math.floor((100 * amount) / item.size) + "%";
      }
      if (amount !== item.size) throw Error("Incomplete file");
      await stream.close();
    } catch (e) {
      await reader.cancel().catch(() => {});
      await stream.abort().catch(() => {});
      throw e;
    }
    progress = "Verifying " + name;
    const hash = sha256.create();
    const local = (await target.getFile()).stream().getReader();
    while (true) {
      const { value, done } = await local.read();
      if (done) break;
      hash.update(value);
    }
    const check = await fetch(root + "verified/" + token);
    if (!check.ok || bytesToHex(hash.digest()) !== (await check.json()).sha256)
      throw Error(
        "Verification failed. Keep the card and retry in a fresh folder.",
      );
  }
  async function save() {
    busy = true;
    feedback = "";
    try {
      const dir = await window.showDirectoryPicker({ mode: "readwrite" });
      const queue = files.filter((f) => selected.includes(f.handle));
      for (const item of queue) {
        await copy(dir, item);
        selected = selected.filter((h) => h !== item.handle);
      }
      feedback = queue.length + " files saved and verified.";
    } catch (e) {
      feedback = String(e) + " Check the destination for incomplete files.";
    } finally {
      busy = false;
      progress = "";
    }
  }
</script>

<section class="card originals">
  <h2>Sony SD card · Wi-Fi Direct</h2>
  <p>
    Full-size files, including original audio. No resizing or conversion. The
    camera must be in Smartphone Connect mode. Finish recording before
    switching.
  </p>
  {#if remote?.mode === "card"}
    <div class="line">
      <button disabled={busy || pending} onclick={list}>Read card</button>
      <button disabled={busy || pending} onclick={() => send("disconnect")}>
        Disconnect
      </button>
    </div>
    {#if files.length}
      <div class="line">
        <button
          disabled={busy}
          onclick={() =>
            (selected =
              selected.length === files.length
                ? []
                : files.map((f) => f.handle))}
        >
          {selected.length === files.length ? "Clear" : "Select all"}
        </button>
        {#if supportsFolder}<button
            class="primary"
            disabled={busy || !selected.length}
            onclick={save}
          >
            Verify to folder ({selected.length})
          </button>{/if}
      </div>
      {#if !supportsFolder}<p>
          For verified folder copies use a desktop browser with directory access
          on HTTPS or localhost. Direct downloads below use your browser’s
          download manager.
        </p>{/if}
    {/if}
    <p role="status">{feedback} {progress}</p>
    {#each files as file}
      <div class="row">
        <label>
          {#if supportsFolder}<input
              type="checkbox"
              disabled={busy}
              value={file.handle}
              bind:group={selected}
            />{/if}
          {file.name} · {(file.size / 1e6).toFixed(2)} MB
        </label>
        {#if !busy}<a
            href={root + "originals/" + file.handle}
            download={file.name}
          >
            Download
          </a>{/if}
      </div>
    {/each}
  {:else if remote?.mode === "wifi" || remote?.mode === "ble"}
    <button disabled={pending} onclick={() => send("disconnect")}>
      Disconnect remote
    </button>
  {:else}
    <p>
      Turn PC Remote off. Open Smartphone Connect on the camera and join its
      Wi-Fi Direct network from the Iris host. Keep a separate network
      connection to the laptop.
    </p>
    {#if remote?.card}<button disabled={pending} onclick={() => send("card")}>
        Connect to card
      </button>
    {:else}<p>
        Configure IRIS_CARD_IP on the Iris host to enable wireless import.
      </p>{/if}
  {/if}
</section>

<style>
  .originals {
    padding: 24px;
    display: grid;
    gap: 18px;
  }
  .line {
    flex-wrap: wrap;
  }
  label {
    display: flex;
    align-items: center;
    gap: 10px;
    overflow-wrap: anywhere;
  }
  input {
    width: 18px;
    height: 18px;
    margin: 0;
    accent-color: var(--active);
  }
</style>
