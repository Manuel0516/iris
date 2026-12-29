<script lang="ts">
  import type { Remote } from "./api";
  let {
    remote,
    send,
    pending,
  }: {
    remote: Remote;
    send: (op: string, body?: Record<string, number>) => Promise<void>;
    pending: boolean;
  } = $props();
  let search = $state(""),
    group = $state("All"),
    include = $state(false);
  const filtered = $derived(
    remote.fields.filter(
      (f) =>
        (group === "All" || group === f.Group) &&
        (include || Object.keys(f.Values).length) &&
        (f.Name + " " + f.Code.toString(16))
          .toLowerCase()
          .includes(search.toLowerCase()),
    ),
  );
  function exportReport() {
    const data = {
      model: remote.device.model,
      version: remote.device.version,
      controls: remote.device.controls,
      fields: remote.fields,
    };
    const uri = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = uri;
    link.download = "iris-camera-settings.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(uri), 3000);
  }
</script>

<p>
  {remote.device.model} · {remote.device.version} · {remote.fields.length} reported
  properties
</p>
<input
  aria-label="Search camera settings"
  type="search"
  placeholder="Search camera settings…"
  bind:value={search}
/>
<select aria-label="Camera setting group" bind:value={group}>
  {#each ["All", ...new Set(remote.fields.map((f) => f.Group))] as g}<option>
      {g}
    </option>{/each}
</select>
<label class="line">
  <input type="checkbox" bind:checked={include} />Show read-only and unknown
  values
</label>
<div class="fields">
  {#each filtered as f (f.Code)}
    <label>
      {f.Name} · {f.Code.toString(16).toUpperCase()}
      {#if Object.keys(f.Values).length}
        <select
          value={f.Raw}
          disabled={pending}
          onchange={(e) => {
            const value = Number(e.currentTarget.value);
            e.currentTarget.value = f.Raw;
            send("set", { code: f.Code, value });
          }}
        >
          {#if !(f.Raw in f.Values)}<option disabled value={f.Raw}>
              {f.Display}
            </option>{/if}
          {#each Object.entries(f.Values) as [key, value]}<option value={key}>
              {value}
            </option>{/each}
        </select>
      {:else}<strong>{f.Display}</strong>{/if}
    </label>
  {:else}<p>No matching settings in the current camera mode.</p>{/each}
</div>

<button onclick={exportReport}>Export camera settings</button>

<style>
  .fields {
    display: grid;
    gap: 14px;
    max-height: 46vh;
    overflow: auto;
  }
  strong {
    display: block;
    color: var(--ink);
  }
  input[type="checkbox"] {
    width: 17px;
    height: 17px;
    margin: 0;
    accent-color: var(--active);
  }
</style>
