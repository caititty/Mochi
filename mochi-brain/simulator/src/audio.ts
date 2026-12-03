import captureURL from './capture.worklet.js?url';

function uuidBytes(id: string) {
  const hex = id.replaceAll('-', '');
  return Uint8Array.from({ length: 16 }, (_, i) => parseInt(hex.slice(i * 2, i * 2 + 2), 16));
}
export function packPCM(turn: string, sequence: number, pcm: ArrayBuffer): ArrayBuffer {
  const result = new ArrayBuffer(36 + pcm.byteLength);
  const bytes = new Uint8Array(result); const view = new DataView(result);
  bytes.set([77, 67, 72, 73, 1, 1, 0, 0]); bytes.set(uuidBytes(turn), 8);
  view.setUint32(24, sequence); view.setUint32(28, sequence * 60);
  view.setUint32(32, pcm.byteLength); bytes.set(new Uint8Array(pcm), 36);
  return result;
}
function readPCM(raw: ArrayBuffer) {
  const view = new DataView(raw);
  if (raw.byteLength < 38 || view.getUint32(0) !== 0x4d434849 || view.getUint8(4) !== 1
    || view.getUint8(5) !== 1 || view.getUint16(6) !== 0 || view.getUint32(32) !== raw.byteLength - 36
    || raw.byteLength > 6436 || raw.byteLength % 2) throw new Error('Invalid audio frame');
  const hex = [...new Uint8Array(raw, 8, 16)].map(x => x.toString(16).padStart(2, '0')).join('');
  const turn = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  return { turn, sequence: view.getUint32(24), view };
}

export class PCMPlayer {
  private context: AudioContext | null = null;
  private turn: string | null = null;
  private rate = 16000;
  private sequence = 0;
  private cursor = 0;
  private ended = false;
  private started = false;
  private nodes = new Set<AudioBufferSourceNode>();
  constructor(private ack: (turn: string, sequence: number) => void,
    private status: (turn: string, state: string) => void) {}
  async enable() {
    if (!this.context || this.context.state === 'closed') this.context = new AudioContext();
    await this.context.resume();
  }
  begin(turn: string, rate: number) {
    this.cancel(false); this.turn = turn; this.rate = rate;
    this.sequence = 0; this.ended = this.started = false;
    if (!this.context || this.context.state !== 'running') throw new Error('Audio output not enabled');
    this.cursor = this.context.currentTime + 0.04;
  }
  receive(raw: ArrayBuffer) {
    const packet = readPCM(raw);
    if (packet.turn !== this.turn) return;
    if (packet.sequence !== this.sequence++ || this.nodes.size >= 8) throw new Error('Audio sequence/window error');
    const context = this.context!;
    const buffer = context.createBuffer(1, (raw.byteLength - 36) / 2, this.rate);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < samples.length; i++) samples[i] = packet.view.getInt16(36 + i * 2, true) / 32768;
    const source = context.createBufferSource(); source.buffer = buffer; source.connect(context.destination);
    this.cursor = Math.max(this.cursor, context.currentTime + 0.01);
    if (this.cursor - context.currentTime > 1.2) throw new Error('Playback buffer exceeded');
    this.nodes.add(source);
    source.onended = () => {
      source.disconnect(); this.nodes.delete(source);
      if (this.turn !== packet.turn) return;
      this.ack(packet.turn, packet.sequence);
      this.maybeFinished();
    };
    source.start(this.cursor); this.cursor += buffer.duration;
    if (!this.started) { this.started = true; this.status(packet.turn, 'started'); }
  }
  end(turn: string) { if (turn === this.turn) { this.ended = true; this.maybeFinished(); } }
  private maybeFinished() {
    if (this.ended && !this.nodes.size && this.turn) {
      const turn = this.turn; this.turn = null; this.status(turn, 'finished');
    }
  }
  cancel(notify = true) {
    const turn = this.turn; this.turn = null;
    for (const node of this.nodes) { node.onended = null; node.stop(); node.disconnect(); }
    this.nodes.clear();
    if (turn && notify) this.status(turn, 'cancelled');
  }
  close() { this.cancel(false); void this.context?.close(); this.context = null; }
}

export class MicCapture {
  private constructor(private stream: MediaStream, private context: AudioContext,
    private node: AudioWorkletNode, private source: MediaStreamAudioSourceNode) {}
  private stopped = false;
  private flush: (() => void) | null = null;
  static async open(ready: () => void, frame: (data: ArrayBuffer) => void): Promise<MicCapture> {
    const context = new AudioContext({ sampleRate: 16000 });
    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true,
      }});
      await context.audioWorklet.addModule(captureURL);
      await context.resume();
      const source = context.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(context, 'mochi-pcm');
      const capture = new MicCapture(stream, context, node, source);
      node.port.onmessage = event => {
        if (event.data.type === 'frame') frame(event.data.buffer);
        if (event.data.type === 'stopped') capture.flush?.();
      };
      ready(); source.connect(node); node.connect(context.destination);
      return capture;
    } catch (error) {
      stream?.getTracks().forEach(track => track.stop()); await context.close(); throw error;
    }
  }
  async stop() {
    if (this.stopped) return;
    this.stopped = true;
    try {
      await new Promise<void>(resolve => {
        const timer = setTimeout(resolve, 200);
        this.flush = () => { clearTimeout(timer); resolve(); };
        this.node.port.postMessage('stop');
      });
    } finally {
      this.stream.getTracks().forEach(track => track.stop());
      this.source.disconnect(); this.node.disconnect(); this.node.port.close();
      await this.context.close();
    }
  }
}

export function fixturePCM(sequence: number): ArrayBuffer {
  const frame = new ArrayBuffer(1920); const view = new DataView(frame);
  for (let i = 0; i < 960; i++) view.setInt16(i * 2,
    Math.round(Math.sin(2 * Math.PI * 440 * (sequence * 960 + i) / 16000) * 5000), true);
  return frame;
}
