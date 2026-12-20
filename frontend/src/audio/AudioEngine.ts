import type { TrackMixer } from "../types";

interface TrackNodeSet {
  buffer: AudioBuffer | null;
  source: AudioBufferSourceNode | null;
  gain: GainNode;
  pan: StereoPannerNode;
  reverbSend: GainNode;
  mixer: TrackMixer;
}

function createCleanRoomImpulse(ctx: AudioContext, durationSec = 1.25): AudioBuffer {
  const rate = ctx.sampleRate;
  const len = Math.max(1, Math.floor(rate * durationSec));
  const ir = ctx.createBuffer(2, len, rate);
  for (let ch = 0; ch < 2; ch++) {
    const data = ir.getChannelData(ch);
    // Deterministic pseudo-random short room tail so reverb sounds smooth & consistent
    let seed = ch === 0 ? 1337 : 7331;
    for (let i = 0; i < len; i++) {
      seed = (seed * 16807) % 2147483647;
      const noise = (seed / 1073741824) - 1;
      const t = i / rate;
      const env = Math.exp(-t * 3.8) * Math.min(1, t / 0.012);
      data[i] = noise * env * 0.45;
    }
  }
  return ir;
}

/**
 * L0 Real-Time Web Audio Engine:
 * Holds aligned dry stems in browser memory, providing zero-latency Volume/Pan/Mute/Solo/Reverb/Loop
 * and seamless hot-swap when L1 background FluidSynth re-renders a track.
 */
export class AudioEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private limiter: DynamicsCompressorNode | null = null;
  private reverbBus: ConvolverNode | null = null;
  private reverbFilter: BiquadFilterNode | null = null;
  private tracks = new Map<string, TrackNodeSet>();

  private playing = false;
  private startCtxTime = 0;
  private pausedOffset = 0;
  private durationSec = 0;
  private loopEnabled = false;
  private loopStart = 0;
  private loopEnd = 0;
  private rafId: number | null = null;
  private onTimeCb: ((sec: number) => void) | null = null;
  private onEndedCb: (() => void) | null = null;

  private ensureContext(): AudioContext {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.ctx = new AudioCtx();
      this.limiter = this.ctx.createDynamicsCompressor();
      this.limiter.threshold.value = -2.0;
      this.limiter.knee.value = 6.0;
      this.limiter.ratio.value = 8.0;
      this.limiter.attack.value = 0.003;
      this.limiter.release.value = 0.08;

      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = 0.9;

      // Subtle high-passed room reverb send bus (keeps low-mids clean)
      this.reverbFilter = this.ctx.createBiquadFilter();
      this.reverbFilter.type = "highpass";
      this.reverbFilter.frequency.value = 320;
      this.reverbBus = this.ctx.createConvolver();
      this.reverbBus.buffer = createCleanRoomImpulse(this.ctx, 1.25);

      this.reverbFilter.connect(this.reverbBus);
      this.reverbBus.connect(this.masterGain);
      this.masterGain.connect(this.limiter);
      this.limiter.connect(this.ctx.destination);
    }
    return this.ctx;
  }

  setCallbacks(onTime: (sec: number) => void, onEnded: () => void) {
    this.onTimeCb = onTime;
    this.onEndedCb = onEnded;
  }

  getDuration(): number {
    return this.durationSec;
  }

  getCurrentTime(): number {
    if (!this.playing || !this.ctx) return this.pausedOffset;
    const raw = this.pausedOffset + (this.ctx.currentTime - this.startCtxTime);
    if (this.loopEnabled && this.loopEnd > this.loopStart + 0.1) {
      const span = this.loopEnd - this.loopStart;
      if (raw >= this.loopEnd) {
        return this.loopStart + ((raw - this.loopStart) % span);
      }
    }
    return Math.min(this.durationSec, Math.max(0, raw));
  }

  isPlaying(): boolean {
    return this.playing;
  }

  setLoop(enabled: boolean, startSec: number, endSec: number) {
    const wasPlaying = this.playing;
    const cur = this.getCurrentTime();
    this.loopEnabled = enabled;
    this.loopStart = Math.max(0, startSec);
    this.loopEnd = Math.max(this.loopStart + 0.25, endSec);
    if (wasPlaying) {
      this.stopSources();
      this.startSources(Math.min(Math.max(cur, 0), this.durationSec));
    }
  }

  async loadStems(
    items: { trackId: string; url: string | null; mixer: TrackMixer; mtime?: number }[]
  ): Promise<number> {
    const ctx = this.ensureContext();
    const keepIds = new Set(items.map((x) => x.trackId));
    for (const [id, node] of this.tracks.entries()) {
      if (!keepIds.has(id)) {
        try { node.source?.stop(); } catch { /* ignore */ }
        node.gain.disconnect();
        node.pan.disconnect();
        node.reverbSend.disconnect();
        this.tracks.delete(id);
      }
    }

    let maxDur = 0;
    await Promise.all(
      items.map(async (item) => {
        let node = this.tracks.get(item.trackId);
        if (!node) {
          const gain = ctx.createGain();
          const pan = ctx.createStereoPanner();
          const reverbSend = ctx.createGain();
          gain.connect(pan);
          pan.connect(this.masterGain!);
          pan.connect(reverbSend);
          reverbSend.connect(this.reverbFilter!);
          node = { buffer: null, source: null, gain, pan, reverbSend, mixer: { ...item.mixer } };
          this.tracks.set(item.trackId, node);
        } else {
          node.mixer = { ...item.mixer };
        }

        if (item.url) {
          const bust = item.mtime ? `?v=${item.mtime}` : `?v=${Date.now()}`;
          try {
            const res = await fetch(`${item.url}${bust}`);
            if (res.ok) {
              const arr = await res.arrayBuffer();
              node.buffer = await ctx.decodeAudioData(arr.slice(0));
              if (node.buffer.duration > maxDur) maxDur = node.buffer.duration;
            }
          } catch {
            // Keep previous buffer if network hiccups
          }
        }
      })
    );

    this.durationSec = maxDur;
    this.applyAllMixers();
    return maxDur;
  }

  /** L1 Hot-Swap: replace one track's AudioBuffer while keeping playback running smoothly. */
  async hotSwapTrack(trackId: string, url: string, mtime?: number) {
    const ctx = this.ensureContext();
    const node = this.tracks.get(trackId);
    if (!node) return;
    const bust = mtime ? `?v=${mtime}` : `?v=${Date.now()}`;
    const res = await fetch(`${url}${bust}`);
    if (!res.ok) return;
    const arr = await res.arrayBuffer();
    const newBuf = await ctx.decodeAudioData(arr.slice(0));
    node.buffer = newBuf;
    if (newBuf.duration > this.durationSec) this.durationSec = newBuf.duration;

    if (this.playing) {
      const offset = this.getCurrentTime();
      const oldSrc = node.source;
      const newSrc = ctx.createBufferSource();
      newSrc.buffer = newBuf;
      if (this.loopEnabled && this.loopEnd > this.loopStart + 0.1) {
        newSrc.loop = true;
        newSrc.loopStart = this.loopStart;
        newSrc.loopEnd = Math.min(this.loopEnd, newBuf.duration);
      }
      newSrc.connect(node.gain);
      const safeOffset = Math.min(Math.max(0, offset), Math.max(0, newBuf.duration - 0.02));
      newSrc.start(ctx.currentTime + 0.015, safeOffset);
      node.source = newSrc;
      try { oldSrc?.stop(ctx.currentTime + 0.03); } catch { /* ignore */ }
    }
  }

  updateMixer(trackId: string, patch: Partial<TrackMixer>) {
    const node = this.tracks.get(trackId);
    if (!node) return;
    node.mixer = { ...node.mixer, ...patch };
    this.applyAllMixers();
  }

  setAllMixers(map: Record<string, TrackMixer>) {
    for (const [id, mix] of Object.entries(map)) {
      const node = this.tracks.get(id);
      if (node) node.mixer = { ...mix };
    }
    this.applyAllMixers();
  }

  private applyAllMixers() {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const hasSolo = Array.from(this.tracks.values()).some((n) => n.mixer.solo);
    for (const node of this.tracks.values()) {
      const audible = hasSolo ? node.mixer.solo : !node.mixer.mute;
      const targetGain = audible ? Math.max(0, Math.min(1.8, node.mixer.volume)) : 0;
      const targetPan = Math.max(-1, Math.min(1, node.mixer.pan));
      const targetRev = audible ? Math.max(0, Math.min(1, node.mixer.reverb)) * 0.42 : 0;
      node.gain.gain.setTargetAtTime(targetGain, now, 0.018);
      node.pan.pan.setTargetAtTime(targetPan, now, 0.018);
      node.reverbSend.gain.setTargetAtTime(targetRev, now, 0.025);
    }
  }

  private startSources(offsetSec: number) {
    const ctx = this.ensureContext();
    this.startCtxTime = ctx.currentTime;
    this.pausedOffset = Math.max(0, Math.min(offsetSec, Math.max(0, this.durationSec - 0.02)));

    for (const node of this.tracks.values()) {
      if (!node.buffer) continue;
      const src = ctx.createBufferSource();
      src.buffer = node.buffer;
      if (this.loopEnabled && this.loopEnd > this.loopStart + 0.1) {
        src.loop = true;
        src.loopStart = Math.min(this.loopStart, Math.max(0, node.buffer.duration - 0.1));
        src.loopEnd = Math.min(this.loopEnd, node.buffer.duration);
      }
      src.connect(node.gain);
      const startAt = this.pausedOffset;
      if (startAt < node.buffer.duration) {
        src.start(0, startAt);
      }
      node.source = src;
    }
    this.applyAllMixers();
    this.playing = true;
    this.startTick();
  }

  private stopSources() {
    for (const node of this.tracks.values()) {
      if (node.source) {
        try { node.source.stop(); } catch { /* ignore */ }
        node.source.disconnect();
        node.source = null;
      }
    }
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  private startTick() {
    if (this.rafId !== null) cancelAnimationFrame(this.rafId);
    const loop = () => {
      if (!this.playing) return;
      const cur = this.getCurrentTime();
      this.onTimeCb?.(cur);
      if (!this.loopEnabled && this.durationSec > 0 && cur >= this.durationSec - 0.02) {
        this.playing = false;
        this.pausedOffset = 0;
        this.stopSources();
        this.onTimeCb?.(0);
        this.onEndedCb?.();
        return;
      }
      this.rafId = requestAnimationFrame(loop);
    };
    this.rafId = requestAnimationFrame(loop);
  }

  async play(fromSec?: number) {
    const ctx = this.ensureContext();
    if (ctx.state === "suspended") {
      try { await ctx.resume(); } catch { /* ignore */ }
    }
    this.stopSources();
    const startAt = fromSec !== undefined ? fromSec : this.pausedOffset;
    this.startSources(startAt);
  }

  pause() {
    if (!this.playing) return;
    this.pausedOffset = this.getCurrentTime();
    this.playing = false;
    this.stopSources();
  }

  seek(sec: number) {
    const clamped = Math.max(0, Math.min(sec, this.durationSec || sec));
    if (this.playing) {
      this.stopSources();
      this.startSources(clamped);
    } else {
      this.pausedOffset = clamped;
      this.onTimeCb?.(clamped);
    }
  }

  dispose() {
    this.playing = false;
    this.stopSources();
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
    }
  }
}
