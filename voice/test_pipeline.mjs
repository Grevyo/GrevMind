import test from 'node:test';
import assert from 'node:assert/strict';
import { Sentences, VoiceTurn, sseText } from './pipeline.mjs';

test('wake speech is transient and first real audio is measured separately', async () => {
  let clock=0;const played=[];const first=[];const real=[];
  const turn=new VoiceTurn({synthesize:async text=>text,play:async(text,_signal,start)=>{clock+=10;start();played.push(text);},stop:()=>{},now:()=>clock,onFirstAudio:t=>first.push(t),onFirstRealAudio:t=>real.push(t)});
  async function* updates(){yield {text:'Hold on, waking up. ',phase:'wake'};yield {text:'The actual answer. ',phase:'answer'};}
  const result=await turn.run(updates());
  assert.deepEqual(played,['Hold on, waking up.','The actual answer.']);assert.equal(result.spokenText,'The actual answer.');
  assert.deepEqual(first,[10]);assert.deepEqual(real,[20]);assert.equal(result.firstRealAudio,20);
});

test('speaks completed sentences before the whole reply exists', () => {
  const split = new Sentences();
  assert.deepEqual(split.push('First sentence. '), ['First sentence.']);
  assert.deepEqual(split.push('Second bit'), []);
  assert.deepEqual(split.push('', true), ['Second bit']);
});
test('does not split decimals or read a streamed code fence', () => {
  const split = new Sentences();
  assert.deepEqual(split.push('It took 2.5 seconds. ```py\nprint(3.'), ['It took 2.5 seconds.']);
  assert.deepEqual(split.push('14)\n```\nDone. ', true), ['Done.']);
});
test('interruption discards a late TTS result before playback', async () => {
  let finish; let plays = 0; let stops = 0;
  const turn = new VoiceTurn({ synthesize: () => new Promise(resolve => { finish = resolve; }),
    play: async () => { plays++; }, stop: () => { stops++; } });
  async function* model() { yield 'Hello. '; }
  const pending = turn.run(model());
  while (!finish) await new Promise(resolve => setImmediate(resolve));
  turn.interrupt(); finish(Buffer.alloc(10));
  const result = await pending;
  assert.equal(plays, 0); assert.equal(stops, 1); assert.equal(result.spokenText, '');
});
test('interruption stops current audio and retains only completed sentences', async () => {
  let started; let stop;
  const turn = new VoiceTurn({ synthesize: async () => Buffer.alloc(10),
    play: (_pcm, signal, onStart) => new Promise(resolve => { started = true; onStart(); signal.addEventListener('abort', resolve); }),
    stop: () => { stop = true; } });
  async function* model() { yield 'First. Second. '; }
  const pending = turn.run(model());
  while (!started) await new Promise(resolve => setImmediate(resolve));
  turn.interrupt(); const result = await pending;
  assert.equal(stop, true); assert.equal(result.spokenText, ''); assert.equal(result.interrupted, true);
});
test('SSE parsing preserves UTF-8 split across network chunks', async () => {
  const encoded = new TextEncoder().encode('data: '+JSON.stringify({ choices: [{ delta: { content: 'Alright—go on.' } }] })+'\n\ndata: [DONE]\n\n');
  const body = new ReadableStream({ start(c) { for (const byte of encoded) c.enqueue(Uint8Array.of(byte)); c.close(); } });
  const output=[]; for await (const text of sseText(new Response(body))) output.push(text);
  assert.equal(output.join(''),'Alright—go on.');
});
test('a broken model stream is not treated as a completed spoken reply', async () => {
  const response = new Response('data: {"choices":[{"delta":{"content":"Incomplete"}}]}\n\n');
  await assert.rejects(async () => { for await (const _ of sseText(response)) {} }, /IncompleteCoreStream/);
});
