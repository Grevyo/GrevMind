import { readFileSync } from 'node:fs';
import { Readable } from 'node:stream';
import { randomUUID } from 'node:crypto';
import { createServer } from 'node:http';
import { Client, Events, GatewayIntentBits, SlashCommandBuilder, MessageFlags, PermissionFlagsBits, ChannelType } from 'discord.js';
import { joinVoiceChannel, createAudioPlayer, createAudioResource, entersState,
  VoiceConnectionStatus, AudioPlayerStatus, EndBehaviorType, StreamType } from '@discordjs/voice';
import prism from 'prism-media';
import { VoiceTurn, sseText } from './pipeline.mjs';

const config = JSON.parse(readFileSync(process.env.DISCORD_CONFIG, 'utf8'));
const key = process.env.DISCORD_API_KEY;
if (!key || key.length < 32) throw new Error('Local adapter key required');
const core = new URL(process.env.CORE_URL || 'http://core:8000');
const speech = new URL(process.env.SPEECH_URL || 'http://speech:8001');
for (const endpoint of [core, speech]) {
  if (endpoint.protocol !== 'http:' || !['core', 'speech', 'grevmind-core', 'grevmind-speech', '127.0.0.1', 'localhost'].includes(endpoint.hostname)) {
    throw new Error('Only the local core and speech services are allowed');
  }
}
const client = new Client({ intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildVoiceStates], allowedMentions: { parse: [] } });
const calls = new Map();
let commandsReady = false;
const health = createServer((request, response) => {
  const ready = client.isReady() && commandsReady;
  response.writeHead(request.url === '/health' && ready ? 200 : 503, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify({ ready, calls: calls.size }));
}).listen(8002, '127.0.0.1');
const headers = { Authorization: 'Bearer ' + key, 'X-GrevMind-Input': 'voice' };
const log = data => console.log(JSON.stringify(data)); // Metadata only: never tokens, raw audio or transcripts.

async function json(base, path, data, signal, timeout = 20000) {
  const response = await fetch(new URL(path, base), { method: data === undefined ? 'GET' : 'POST',
    headers: { ...headers, 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(timeout)]) : AbortSignal.timeout(timeout) });
  if (!response.ok) throw new Error('LocalHTTP' + response.status);
  return response.json();
}
function wav(pcm) {
  const result = Buffer.alloc(44 + pcm.length);
  result.write('RIFF', 0); result.writeUInt32LE(36 + pcm.length, 4); result.write('WAVEfmt ', 8);
  result.writeUInt32LE(16, 16); result.writeUInt16LE(1, 20); result.writeUInt16LE(2, 22);
  result.writeUInt32LE(48000, 24); result.writeUInt32LE(192000, 28);
  result.writeUInt16LE(4, 32); result.writeUInt16LE(16, 34);
  result.write('data', 36); result.writeUInt32LE(pcm.length, 40); pcm.copy(result, 44);
  return result;
}
function playback(state, pcm, signal, onStart) {
  if (!pcm.length || pcm.length % 4) return Promise.reject(new Error('InvalidSpeechPCM'));
  return new Promise((resolve, reject) => {
    const cleanup = () => { state.player.off(AudioPlayerStatus.Playing, start); state.player.off(AudioPlayerStatus.Idle, done); state.player.off('error', fail); signal.removeEventListener('abort', cancel); };
    const start = () => { onStart(); };
    const done = () => { cleanup(); resolve(); };
    const fail = () => { cleanup(); reject(new Error('VoicePlaybackFailed')); };
    const cancel = () => { state.player.stop(true); cleanup(); resolve(); };
    if (signal.aborted) return cancel();
    state.player.once(AudioPlayerStatus.Playing, start); state.player.once(AudioPlayerStatus.Idle, done); state.player.once('error', fail);
    signal.addEventListener('abort', cancel, { once: true });
    try { state.player.play(createAudioResource(Readable.from([pcm]), { inputType: StreamType.Raw })); } catch { fail(); }
  });
}
async function respond(state, eventId, speechEnd, turnEpoch) {
  if (turnEpoch !== state.epoch || state.closed) return;
  const turn = new VoiceTurn({
    stop: () => state.player.stop(true),
    synthesize: async (text, signal) => {
      const response = await fetch(new URL('/synthesize', speech), { method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }), signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]) });
      if (!response.ok) throw new Error('SpeechHTTP' + response.status);
      return Buffer.from(await response.arrayBuffer());
    },
    play: (pcm, signal, onStart) => playback(state, pcm, signal, onStart),
    onFirstAudio: timestamp => log({ event: 'first_any_audio', event_id: eventId,
      metric: 'received-vad-end-to-player-start', seconds: (timestamp - speechEnd) / 1000 }),
    onFirstRealAudio: timestamp => log({ event: 'first_audio', event_id: eventId,
      metric: 'received-vad-end-to-real-answer-player-start', seconds: (timestamp - speechEnd) / 1000 }),
  });
  state.turn = turn;
  async function* generate() {
    const response = await fetch(new URL('/v1/chat/completions', core), { method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: 'grevmind', event_id: eventId, stream: true }),
      signal: AbortSignal.any([turn.controller.signal, AbortSignal.timeout(120000)]) });
    yield* sseText(response, true);
  }
  const result = await turn.run(generate());
  if (result.spokenText) await json(core, '/v1/discord/delivered', { event_id: eventId, text: result.spokenText });
  log({ event: 'voice_turn_finished', event_id: eventId, interrupted: result.interrupted, error: result.error });
  if (state.turn === turn) state.turn = null;
}
async function utterance(state, userId, member, buffers, firstFrameAt, interruptedBot, epoch) {
  let pcm = Buffer.concat(buffers); buffers.forEach(buffer => buffer.fill(0)); buffers.length = 0;
  let input = wav(pcm); pcm.fill(0); pcm = null;
  let transcript;
  try {
    const response = await fetch(new URL('/transcribe', speech), { method: 'POST', headers: { ...headers, 'Content-Type': 'audio/wav' },
      body: input, signal: AbortSignal.timeout(20000) });
    if (!response.ok) throw new Error('STTHTTP' + response.status);
    transcript = await response.json();
  } finally { input.fill(0); input = null; }
  if (!transcript.text?.trim() || state.closed) return;
  const eventId = 'voice:' + randomUUID();
  const decision = await json(core, '/v1/discord/event', { id: eventId, server: state.guild.id, author: userId,
    speaker: member.displayName, username: member.user.username, text: transcript.text, interrupting_bot: interruptedBot });
  log({ event: 'transcribed', event_id: eventId, stt_seconds: transcript.processing_seconds, mode: decision.mode });
  if (decision.mode === 'stop') { state.turn?.interrupt(); state.player.stop(true); return; }
  if (!['direct', 'consider'].includes(decision.mode) || epoch !== state.epoch || state.closed) return;
  const speechEnd = firstFrameAt + transcript.vad_end_seconds * 1000;
  await respond(state, eventId, speechEnd, epoch);
}
function receive(state, userId) {
  if (state.closed || userId === client.user.id || state.receiving.has(userId) || state.receiving.size >= 8) return;
  const cached = state.guild.members.cache.get(userId);
  if (cached?.user.bot) return;
  const interruptedBot = Boolean(state.turn); state.epoch++; state.turn?.interrupt();
  const epoch = state.epoch;
  const input = state.connection.receiver.subscribe(userId, { end: { behavior: EndBehaviorType.AfterSilence, duration: 300 } });
  const decoder = new prism.opus.Decoder({ rate: 48000, channels: 2, frameSize: 960 });
  const buffers = []; let bytes = 0; let firstFrameAt = null; let discarded = false;
  state.receiving.set(userId, { input, decoder, buffers });
  input.pipe(decoder);
  decoder.on('data', buffer => {
    if (firstFrameAt === null) firstFrameAt = performance.now();
    bytes += buffer.length;
    if (bytes > 192000 * 30) { discarded = true; buffers.forEach(b => b.fill(0)); buffers.length = 0; return; }
    if (!discarded) buffers.push(Buffer.from(buffer));
  });
  let finished = false;
  const cleanup = () => {
    state.receiving.delete(userId);
    buffers.forEach(buffer => buffer.fill(0)); buffers.length = 0;
    input.unpipe(decoder); input.destroy(); decoder.destroy();
  };
  const failed = error => {
    if (finished) return; finished = true; discarded = true;
    log({ event: 'voice_receive_failed', error: error.name }); cleanup();
  };
  input.on('error', failed); decoder.on('error', failed);
  decoder.on('close', () => { if (!finished) { finished = true; cleanup(); } });
  decoder.on('end', async () => {
    if (finished) return; finished = true;
    state.receiving.delete(userId);
    try {
      const member = cached || await state.guild.members.fetch(userId);
      if (!discarded && !state.closed && !member.user.bot && bytes >= 19200) {
        await utterance(state, userId, member, buffers, firstFrameAt, interruptedBot, epoch);
      }
    } catch (error) { log({ event: 'voice_utterance_failed', error: error.name }); }
    finally { cleanup(); }
  });
}
function leave(guildId) {
  const state = calls.get(guildId); if (!state) return;
  state.closed = true; state.turn?.interrupt(); state.player.stop(true);
  for (const { input, decoder, buffers } of state.receiving.values()) { buffers.forEach(b => b.fill(0)); input.destroy(); decoder.destroy(); }
  state.connection.destroy(); calls.delete(guildId);
}
async function ready() {
  if (client.user.id !== config.application_id) { client.destroy(); return; }
  const guild = await client.guilds.fetch(config.guild_id);
  const existing = await guild.commands.fetch();
  for (const [name, description] of [['join', 'Invite GrevMind into your current voice channel'], ['leave', 'Ask GrevMind to leave voice']]) {
    if (!existing.some(command => command.name === name && command.description === description)) {
      await guild.commands.create(new SlashCommandBuilder().setName(name).setDescription(description));
    }
  }
  commandsReady = true;
  log({ event: 'voice_gateway_ready', voice_library: '0.19.2', auto_join: false });
}
client.once(Events.ClientReady, () => ready().catch(error => {
  log({ event: 'voice_ready_failed', error: error.name }); client.destroy(); health.close(); process.exitCode = 1;
}));
async function handleInteraction(interaction) {
  if (!interaction.isChatInputCommand() || interaction.guildId !== config.guild_id || !['join', 'leave'].includes(interaction.commandName)) return;
  await interaction.deferReply({ flags: MessageFlags.Ephemeral });
  let pendingConnection = null;
  try {
    if (interaction.commandName === 'leave') { leave(interaction.guildId); await interaction.editReply('Left voice.'); return; }
    await json(core, '/health'); await json(speech, '/health');
    const channel = interaction.guild.voiceStates.cache.get(interaction.user.id)?.channel;
    if (!channel || channel.type !== ChannelType.GuildVoice) { await interaction.editReply('Join a normal voice channel first.'); return; }
    const permissions = channel.permissionsFor(interaction.guild.members.me);
    if (!permissions?.has([PermissionFlagsBits.ViewChannel, PermissionFlagsBits.Connect, PermissionFlagsBits.Speak])) {
      await interaction.editReply('I need permission to view, connect and speak in that channel.'); return;
    }
    leave(interaction.guildId);
    const connection = pendingConnection = joinVoiceChannel({ channelId: channel.id, guildId: interaction.guildId,
      adapterCreator: interaction.guild.voiceAdapterCreator, selfDeaf: false, selfMute: false });
    await entersState(connection, VoiceConnectionStatus.Ready, 20000);
    if (!connection.state.networking?.state?.dave) { connection.destroy(); throw new Error('DAVERequired'); }
    const player = createAudioPlayer(); connection.subscribe(player);
    const state = { guild: interaction.guild, connection, player, receiving: new Map(), turn: null, closed: false, epoch: 0 };
    calls.set(interaction.guildId, state);
    pendingConnection = null;
    player.on('error', error => { state.turn?.interrupt(); log({ event: 'voice_player_failed', error: error.name }); });
    connection.receiver.speaking.on('start', userId => receive(state, userId));
    connection.on(VoiceConnectionStatus.Disconnected, () => { leave(interaction.guildId); });
    await interaction.editReply('Joined. Say GrevMind when you want me; /leave disconnects me.');
    log({ event: 'voice_joined', guild_id: interaction.guildId, dave_session_present: true });
  } catch (error) { pendingConnection?.destroy(); log({ event: 'voice_command_failed', error: error.name }); await interaction.editReply('Voice is not ready yet. Check the GrevMind service status.'); }
}
client.on(Events.InteractionCreate, interaction => handleInteraction(interaction).catch(error => log({ event: 'voice_interaction_failed', error: error.name })));
client.on(Events.Error, error => log({ event: 'discord_error', error: error.name }));
process.on('SIGTERM', () => { for (const id of calls.keys()) leave(id); client.destroy(); health.close(); });
client.login(config.token).catch(error => { log({ event: 'voice_login_failed', error: error.name }); health.close(); client.destroy(); process.exitCode = 1; });
