// Seek over the media data when the index is at the end of a camera file.
export async function inspect(file: File) {
  const { createFile, MP4BoxBuffer } = await import("mp4box");
  const reader = createFile(false);
  let result: string[] | undefined;
  reader.onReady = (movie) => {
    result = movie.audioTracks.map(({ audio, codec, bitrate }) => {
      const fields = [codec];
      if (audio) {
        if (audio.channel_count) fields.push(audio.channel_count + " ch");
        if (audio.sample_rate) fields.push(audio.sample_rate + " Hz");
        // AAC sample_size describes the decoder interface, not the capture bit depth.
        if (
          ["lpcm", "sowt", "twos", "ipcm", "in24", "in32"].includes(codec) &&
          audio.sample_size
        )
          fields.push(audio.sample_size + " bit");
      }
      if (Number.isFinite(bitrate) && bitrate > 0)
        fields.push(Math.round(bitrate / 1000) + " kb/s");
      return fields.join(" · ");
    });
  };
  let offset = 0;
  for (let n = 0; n < 64 && offset < file.size && !result; n++) {
    const chunk = await file.slice(offset, offset + 1024 * 1024).arrayBuffer();
    const next = reader.appendBuffer(
      MP4BoxBuffer.fromArrayBuffer(chunk, offset),
    );
    if (!Number.isFinite(next) || next <= offset) break;
    offset = next;
  }
  if (!result) throw new Error("Unsupported or incomplete media index");
  return result;
}
