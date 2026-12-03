import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';

for (const rate of [16000, 48000]) {
  test(`capture worklet frames and flushes mono PCM at ${rate} Hz`, () => {
    let Processor;
    const messages = [];
    vm.runInNewContext(readFileSync(new URL('../src/capture.worklet.js', import.meta.url), 'utf8'), {
      AudioWorkletProcessor: class { port = { postMessage: value => messages.push(value) }; },
      registerProcessor: (name, ctor) => { assert.equal(name, 'mochi-pcm'); Processor = ctor; },
      sampleRate: rate, Int16Array, ArrayBuffer, DataView, Math,
    });
    const processor = new Processor();
    const block = new Float32Array(128).fill(.25);
    for (let i = 0; i < Math.ceil(rate * .065 / 128); i++) {
      const output = new Float32Array(128).fill(1);
      assert.equal(processor.process([[block]], [[output]]), true);
      assert.ok(output.every(value => value === 0)); // Never monitor microphone into speakers.
    }
    const frame = messages.find(value => value.type === 'frame');
    assert.equal(frame.buffer.byteLength, 1920);
    assert.equal(new DataView(frame.buffer).getInt16(0, true), 8192);
    processor.port.onmessage({ data: 'stop' });
    assert.equal(messages.at(-1).type, 'stopped');
    assert.equal(processor.process([[block]], []), false);
  });
}
