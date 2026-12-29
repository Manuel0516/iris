// Accumulate each sample on the audio thread, then send only summary data.
// Leave the output silent to avoid feeding the microphone back to speakers.
class Meter extends AudioWorkletProcessor {
  frames = 0;
  peaks = [0, 0];
  energy = [0, 0];
  process([input]) {
    if (!input.length) return true;
    const channels = Math.min(input.length, 2);
    for (let i = 0; i < channels; i++) {
      for (const sample of input[i]) {
        this.peaks[i] = Math.max(this.peaks[i], Math.abs(sample));
        this.energy[i] += sample * sample;
      }
    }
    this.frames += input[0].length;
    if (this.frames >= sampleRate / 15) {
      this.port.postMessage(
        this.peaks.slice(0, channels).map((peak, i) => ({
          peak: 20 * Math.log10(peak),
          rms: 10 * Math.log10(this.energy[i] / this.frames),
        })),
      );
      this.peaks.fill(0);
      this.energy.fill(0);
      this.frames = 0;
    }
    return true;
  }
}
registerProcessor("iris-meter", Meter);
