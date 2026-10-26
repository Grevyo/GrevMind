// Pure streaming/interrupt logic. Transport, models and audio players are injected.
export class Sentences {
  constructor() { this.pending = ''; this.inCode = false; }
  push(text, final = false) {
    this.pending += text;
    const output = [];
    const clean = value => value.replace(/[*_`#]/g, '').trim();
    while (this.pending) {
      if (this.inCode) {
        const end = this.pending.indexOf('```');
        if (end < 0) { this.pending = final ? '' : this.pending.slice(-2); break; }
        this.pending = this.pending.slice(end + 3); this.inCode = false; continue;
      }
      const fence = this.pending.indexOf('```');
      const source = this.pending + (final ? ' ' : '');
      const pattern = /[.!?]["”’']*\s+/g;
      let boundary = -1;
      for (const match of source.matchAll(pattern)) {
        const prefix = source.slice(0, match.index + 1);
        if (/\b(?:Mr|Mrs|Ms|Dr|Prof|St|vs|etc)\.$/i.test(prefix)) continue;
        boundary = match.index + match[0].trimEnd().length; break;
      }
      if (fence >= 0 && (boundary < 0 || fence < boundary)) {
        const part = clean(this.pending.slice(0, fence)); if (part) output.push(part);
        this.pending = this.pending.slice(fence + 3); this.inCode = true; continue;
      }
      if (boundary >= 0) {
        const part = clean(this.pending.slice(0, boundary)); if (part) output.push(part);
        this.pending = this.pending.slice(boundary).trimStart(); continue;
      }
      if (final) { const part = clean(this.pending); if (part) output.push(part); this.pending = ''; }
      break;
    }
    return output;
  }
}

export class VoiceTurn {
  constructor({ synthesize, play, stop, now = () => performance.now(), onFirstAudio = () => {} }) {
    this.synthesize = synthesize; this.play = play; this.stop = stop; this.now = now;
    this.onFirstAudio = onFirstAudio; this.controller = new AbortController();
    this.cancelled = false; this.spoken = []; this.full = ''; this.firstAudio = null;
  }
  interrupt() { this.cancelled = true; this.controller.abort(); this.stop(); }
  async run(stream) {
    const splitter = new Sentences(); let queued = Promise.resolve();
    const enqueue = sentence => {
      queued = queued.then(async () => {
        if (this.cancelled) return;
        const pcm = await this.synthesize(sentence, this.controller.signal);
        if (this.cancelled) return; // Includes a late result from a non-cancellable TTS worker.
        await this.play(pcm, this.controller.signal, () => {
          if (this.firstAudio === null && !this.cancelled) {
            this.firstAudio = this.now(); this.onFirstAudio(this.firstAudio);
          }
        });
        if (!this.cancelled) this.spoken.push(sentence);
      });
      // Attach a rejection handler immediately while generation is still streaming.
      queued.catch(() => {});
    };
    let failure = null;
    try {
      for await (const text of stream) {
        if (this.cancelled) break;
        this.full += text;
        for (const sentence of splitter.push(text)) enqueue(sentence);
      }
      if (!this.cancelled) for (const sentence of splitter.push('', true)) enqueue(sentence);
      await queued;
    } catch (error) {
      if (!this.cancelled) { failure = error.name; this.interrupt(); }
      try { await queued; } catch {}
    }
    return { fullText: this.full, spokenText: this.spoken.join(' '), interrupted: this.cancelled,
      firstAudio: this.firstAudio, error: failure };
  }
}

export async function* sseText(response) {
  if (!response.ok) throw new Error('CoreHTTP' + response.status);
  const decoder = new TextDecoder(); let pending = '';
  for await (const bytes of response.body) {
    pending += decoder.decode(bytes, { stream: true });
    let index;
    while ((index = pending.indexOf('\n')) >= 0) {
      const line = pending.slice(0, index).trim(); pending = pending.slice(index + 1);
      if (!line.startsWith('data:')) continue;
      const value = line.slice(5).trim(); if (value === '[DONE]') return;
      const event = JSON.parse(value);
      if (event.error) throw new Error('CoreStreamError');
      const text = event.choices?.[0]?.delta?.content; if (text) yield text;
    }
  }
  throw new Error('IncompleteCoreStream');
}
