// Mono box-filter resampling and 60 ms PCM framing. No speech recognition here.
class MochiPCM extends AudioWorkletProcessor {
  constructor() {
    super(); this.frame = new Int16Array(960); this.index = 0;
    this.sum = 0; this.count = 0; this.phase = 0; this.stopped = false;
    this.port.onmessage = event => {
      if (event.data !== 'stop') return;
      this.stopped = true;
      if (this.index) this.send();
      this.port.postMessage({ type: 'stopped' });
    };
  }
  send() {
    const buffer = new ArrayBuffer(1920); const view = new DataView(buffer);
    for (let i = 0; i < 960; i++) view.setInt16(i * 2, this.frame[i], true);
    this.port.postMessage({ type: 'frame', buffer }, [buffer]);
    this.frame.fill(0); this.index = 0;
  }
  process(inputs, outputs) {
    for (const output of outputs) for (const channel of output) channel.fill(0);
    if (this.stopped) return false;
    const data = inputs[0]?.[0];
    if (!data) return true;
    for (const sample of data) {
      this.sum += sample; this.count++; this.phase += 16000;
      if (this.phase >= sampleRate) {
        const value = Math.max(-1, Math.min(1, this.sum / this.count));
        this.frame[this.index++] = Math.round(value * (value < 0 ? 32768 : 32767));
        this.sum = this.count = 0; this.phase -= sampleRate;
        if (this.index === 960) this.send();
      }
    }
    return true;
  }
}
registerProcessor('mochi-pcm', MochiPCM);
