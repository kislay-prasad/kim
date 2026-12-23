import { freshTranscript, rotatePreviewRecording, TAIL_MS, VoiceCapture } from '../lib/voiceCapture';
import { filterPlayback, STOP_WORDS } from '../lib/voiceEcho';
import { claimVoiceInput } from '../lib/chatRecording';
import { holdMicrophone, requestMicrophone, requestsMicOff } from '../lib/voiceMicrophone';
import { installedVoices, localVoice, speakLocal } from '../lib/systemSpeech';
import { LocalDictation } from '../components/LocalDictation';
import { appendDictation, dictationInput } from '../lib/localDictation';
import { LavaLogo } from '../components/LavaLogo';
import { KimFace } from '../components/KimFace';
import { avatarPose } from '../lib/avatarPose';
import { kimVoiceOr } from '../lib/speechFallback';
import { VoiceGuide } from '../components/VoiceGuide';
import { VoiceProjects } from '../components/VoiceProjects';
import { SavedMemories } from '../components/SavedMemories';
import { canAnnounceEvent, PreviewPlayback, rememberTurn, voiceCommand } from '../lib/voiceSession';
import { useCallback, useEffect, useRef, useState } from 'react';
import type React from 'react';
import { useNavigate } from 'react-router';
import { FolderKanban, History, Mic, MicOff, Send, Settings2, Shapes, Square, X } from 'lucide-react';
import { authHeaders, isTauri } from '../lib/api';
import { startFrameLoop } from '../lib/frameLoop';
import { setBackgroundListening, showKim, wantsHandsFree } from '../lib/handsFree';
import { voiceFetch, synthesizeSpeech, transcribeAudio } from '../lib/localVoice';
import { VoiceTiming } from '../lib/voiceTiming';
import { OrderedSpeech } from '../lib/orderedSpeech';
import { DESIGNS, designOf, drawCore, paletteFor, type Design, type Spoken } from '../lib/coreDesigns';
import { UltronTour, VOICE } from '../components/UltronTour';
import { resolveOrbState, splitStatusFrames, type Effort, type OrbEvent } from '../lib/orbStates';

/**
 * Ultron voice mode — a holographic HUD around a reactive core.
 * Loop: listen, transcribe, ask the local assistant, speak, then listen again.
 * The core is one of two designs drawn on a canvas (lib/coreDesigns.ts).
 */

type Phase = 'idle' | 'listening' | 'thinking' | 'speaking';
type Look = 'orb' | 'humanoid';
type Line = { role: 'user' | 'ultron' | 'system'; text: string; meta?: string };

const KOKORO_VOICES = [
  ['bm_george', 'George — British male'],
  ['bm_lewis', 'Lewis — British male'],
  ['bf_emma', 'Emma — British female'],
  ['bf_isabella', 'Isabella — British female'],
  ['am_adam', 'Adam — American male'],
  ['am_michael', 'Michael — American male'],
  ['af_heart', 'Heart — American female'],
  ['af_bella', 'Bella — American female'],
] as const;

type Settings = {
  design: Design;
  lang: 'en-IN' | 'en-GB' | 'en-US' | 'hi-IN';
  engine: 'browser' | 'kokoro';
  browserVoice: string; // '' = best British voice available
  kokoroVoice: string;
  rate: number;
  model: 'gemini' | 'ollama';
  replyStyle: 'short' | 'detailed';
  callMe: string;
  creator: string; // used only on this PC, never sent to the cloud model
  wakeWord: boolean;
  handsFree: boolean;
  sensitivity: number; // 1 (noisy room) .. 5 (quiet room)
  pauseMs: number; // silence that ends your sentence
  bargeIn: boolean; // talking while KIM speaks interrupts it
};

const DEFAULTS: Settings = {
  design: 'rings',
  lang: 'en-IN',
  engine: 'kokoro',
  browserVoice: '',
  kokoroVoice: 'bm_george',
  rate: 1.05,
  model: 'ollama',
  replyStyle: 'short',
  callMe: 'sir',
  creator: '',
  wakeWord: false,
  handsFree: false,
  sensitivity: 3,
  pauseMs: 1600,
  bargeIn: true,
};

const ONSET_MS = 120;
const MAX_UTTERANCE_MS = 20000;
const IDLE_RECORDER_RESET_MS = 12000;

const FOLLOW_UP_MS = 30000; // wake word needed again after 30 s of quiet
// Saying just one of these while Ultron talks stops it, with no reply.
const LEARN_VOICE = /\b(learn|train on|record|set up|remember) my voice\b/i;
const THRESHOLDS = [0.035, 0.026, 0.018, 0.012, 0.008];

function loadSettings(): Settings {
  try {
    const saved = JSON.parse(localStorage.getItem('ultron.settings') || '{}');
    // Ultron -> Ultron: move old saved settings onto Ultron's voice and colour once.
    if (saved.ultron !== 2) Object.assign(saved, { ultron: 2, engine: 'kokoro' });
    // Old cloud defaults are not explicit consent to use Gemini.
    if (saved.engine !== 'browser') saved.engine = 'kokoro';
    if (saved.model !== 'gemini') saved.model = 'ollama';
    return { ...DEFAULTS, ...saved, design: designOf(saved.design) };
  } catch {
    return DEFAULTS;
  }
}

function systemPrompt(s: Settings): string {
  const length =
    s.replyStyle === 'short'
      ? 'Reply in one to three short spoken sentences.'
      : 'Reply thoroughly but conversationally, in short spoken sentences.';
  const language =
    s.lang === 'hi-IN'
      ? 'Reply in simple spoken Hindi written in Devanagari script (keep English tech words in Latin letters).'
      : 'Always reply in English, even if the user mixes in Hindi words.';
  return (
    'You are KIM, a personal AI assistant. You are speaking out loud. Be clear about your capabilities and never claim an action succeeded without evidence. ' +
    'Speech-to-text can mishear; if a request looks garbled, briefly ask the user to repeat it. ' +
    `${language} ${length} Never use markdown, lists, code blocks or emoji. ` +
    (s.callMe ? `Address the user as "${s.callMe}" occasionally. ` : '') +
    `The current time is ${new Date().toLocaleString()}.`
  );
}

function cleanForSpeech(text: string, creator = ''): string {
  const by = creator ? `created by ${creator}` : 'created by my creator';
  return text
    .replace(/<think>[\s\S]*?(<\/think>|$)/g, '')
    // Creator name is applied here, on this PC only; the cloud model never sees it.
    .replace(/\b(created |made |built )?by (your|my|the user's) creator\b/gi, by)
    .replace(/\bbuilt on KIM\b/gi, by)
    .replace(/[*_#`>~]/g, '')
    .replace(/\[(.*?)\]\(.*?\)/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

const WAVE = Array.from({ length: 60 }, (_, i) =>
  (0.12 + Math.sin((i / 60) * Math.PI) ** 2 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.31))).toFixed(2));

export function UltronPage() {
  const navigate = useNavigate();
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const [showSettings, setShowSettings] = useState(false);
  // First run: the setup tour (step VOICE records the owner's voice). null = closed.
  const [tour, setTour] = useState<number | null>(() => (localStorage.getItem('ultron.toured') ? null : 0));
  const tourRef = useRef(tour);
  const voiceSetupSeen = useRef(-1); // -1: not polled yet
  tourRef.current = tour;
  const closeTour = useCallback(() => {
    localStorage.setItem('ultron.toured', '1');
    setTour(null);
  }, []);
  type Action = { ts: number; channel: string; tool: string; args: string; result: string };
  const [actions, setActions] = useState<Action[] | null>(null);
  const openActions = useCallback(() => {
    setActions([]);
    voiceFetch('/v1/ultron/actions?limit=150', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : { actions: [] }))
      .then((d) => setActions(d.actions))
      .catch(() => setActions([]));
  }, []);

  const [phase, setPhase] = useState<Phase>('idle');
  const [log, setLog] = useState<Line[]>([]);
  const [draft, setDraft] = useState('');
  const dictating = useRef(false);
  const [dictation, setDictation] = useState<string | null>(null);
  const [dictationIssue, setDictationIssue] = useState('');
  const [metrics, setMetrics] = useState<ReturnType<VoiceTiming['result']>>(null);
  const [diagnostics, setDiagnostics] = useState<string[]>([]);
  const [showGuide, setShowGuide] = useState(false);
  const [showProjects, setShowProjects] = useState(false);
  const [checking, setChecking] = useState(false);
  const checkServices = async () => {
    setChecking(true);
    try {
      const response = await voiceFetch('/v1/ultron/diagnostics', { headers: authHeaders() });
      if (!response.ok) throw new Error();
      const result = await response.json();
      setDiagnostics([result.chat, result.input, result.output, result.cloud]);
    } catch {
      setDiagnostics(['Cannot reach KIM. Check that the local service is running.']);
    } finally {
      setChecking(false);
    }
  };

  const [now, setNow] = useState(() => new Date());
  const [speechIssue, setSpeechIssue] = useState('');
  const speechRef = useRef<AbortController | null>(null);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const phaseRef = useRef<Phase>('idle');
  const levelRef = useRef(0);
  const waveRef = useRef<HTMLDivElement>(null);
  // The latest words each way, for the ancient script design.
  const wordsRef = useRef<Partial<Record<Spoken['who'], { text: string; at: number }>>>({});
  // What the orb reacts to beyond the phase: effort and tools from the brain's
  // status frames, and one-off beats (performance.now() times).
  const orbRef = useRef({ effort: 'easy' as Effort, tools: 0, wakeAt: -Infinity, doneAt: -Infinity, errorAt: -Infinity });
  const orbBeat = useCallback((beat: 'wakeAt' | 'doneAt' | 'errorAt') => {
    orbRef.current[beat] = performance.now();
  }, []);

  const ctxRef = useRef<AudioContext | null>(null);
  const micRequest = useRef<AbortController | null>(null);
  const [requestingMic, setRequestingMic] = useState(false);
  const streamRef = useRef<MediaStream | null>(null);
  const micAnalyserRef = useRef<AnalyserNode | null>(null);

  const outAnalyserRef = useRef<AnalyserNode | null>(null);
  const [capture] = useState(() => new VoiceCapture());
  const vadRef = useRef({ floor: 0.01, aboveSince: 0, belowSince: 0, speech: false, speechStart: 0, recStart: 0 });

  const abortRef = useRef<AbortController | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);
  const conversation = useRef<string | null>(null);
  const previewRef = useRef<string | null>(null);
  if (conversation.current === null) conversation.current = crypto.randomUUID();
  const historyRef = useRef<Array<{ role: string; content: string }>>([]);
  const runIdRef = useRef(0);
  const awakeRef = useRef(0); // follow-ups skip the wake word until this time
  const spokenRef = useRef(''); // reply currently being spoken (echo filter)
  const spokeAtRef = useRef(0); // when KIM last finished speaking
  const [awakeUntil, setAwakeUntil] = useState(0);
  const update = (patch: Partial<Settings>) =>
    setSettings((s) => {
      const next = { ...s, ...patch };
      try {
        localStorage.setItem('ultron.settings', JSON.stringify(next));
      } catch {
        /* private mode: settings just don't persist */
      }
      return next;
    });

  // Ultron's look (orb or humanoid) is saved on the server, so a voice command, this panel and the
  // Settings page agree. It is kept apart from the orb settings: switching must not restart the mic loop.
  const [look, setLookState] = useState<Look>('orb');
  const lookRef = useRef<Look>('orb');
  lookRef.current = look;
  const setLook = (v: Look) => {
    setLookState(v);
    voiceFetch(`/v1/ultron/sentinel?on=${v === 'humanoid'}`, { method: 'POST', headers: authHeaders() }).catch(() => undefined);
  };

  const systemSpeakingRef = useRef(false);
  const [usingWindowsVoice, setUsingWindowsVoice] = useState(false);
  // The humanoid follows this window's voice, or the desktop app's wake-word voice when this window is idle.
  const faceRef = useRef<HTMLCanvasElement>(null);
  const desktopPhase = useRef<Phase>('idle');
  useEffect(() => {
    if (look !== 'humanoid') return;
    const states = new Map<string, Phase>([
      ['hearing', 'listening'], ['follow', 'listening'], ['thinking', 'thinking'], ['speaking', 'speaking'],
    ]);
    let active = true;
    const slow = setInterval(() => {
      if (document.hidden || phaseRef.current !== 'idle') return;
      voiceFetch('/v1/ultron/presence', { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => { if (active) desktopPhase.current = states.get(d?.state) ?? 'idle'; })
        .catch(() => { if (active) desktopPhase.current = 'idle'; });
    }, 700);
    return () => { active = false; clearInterval(slow); desktopPhase.current = 'idle'; };
  }, [look]);
  // Which side panels are folded away, remembered between visits.
  const [folded, setFolded] = useState<Record<string, boolean>>(() => {
    try { return JSON.parse(localStorage.getItem('ultron.folded') || '{}'); } catch { return {}; }
  });
  const fold = (k: string) => setFolded((f) => {
    const next = { ...f, [k]: !f[k] };
    try { localStorage.setItem('ultron.folded', JSON.stringify(next)); } catch { /* not saved */ }
    return next;
  });

  const go = useCallback((p: Phase) => {
    phaseRef.current = p;
    setPhase(p);
  }, []);

  const say = useCallback((line: Line) => setLog((l) => [...l.slice(-60), line]), []);

  // ---------------------------------------------------------------- recording
  const startRecorder = useCallback(() => {
    const stream = streamRef.current;
    if (!stream) return;
    const recStart = performance.now();
    capture.start(stream);
    Object.assign(vadRef.current, { speech: false, aboveSince: 0, belowSince: 0, recStart });
  }, [capture]);

  /** Back to listening if the mic is live, else standby. */
  const resume = useCallback(() => {
    if (!streamRef.current) return go('idle');
    go('listening');
    if (!capture.active) startRecorder();
  }, [capture, go, startRecorder]);

  // ----------------------------------------------------------------- speaking
  const playKokoro = useCallback(async (blob: Blob, runId: number, timing?: VoiceTiming) => {
    const ctx = ctxRef.current ?? new AudioContext();
    ctxRef.current = ctx;
    if (!outAnalyserRef.current) {
      const out = ctx.createAnalyser();
      out.fftSize = 1024;
      out.connect(ctx.destination);
      outAnalyserRef.current = out;
    }
    const buf = await ctx.decodeAudioData(await blob.arrayBuffer());
    if (runId !== runIdRef.current) return;
    if (ctx.state !== 'running' || !buf.length) throw new Error('Audio output unavailable');
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(outAnalyserRef.current!);
    sourceRef.current = src;
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      await new Promise<void>((resolve, reject) => {
        src.onended = () => resolve();
        timer = setTimeout(() => reject(new Error('Playback stalled')), buf.duration * 1000 + 5000);
        src.start();
        timing?.audio();
      });
    } finally {
      clearTimeout(timer);
      src.onended = null;
      try { src.stop(); } catch { /* failed to start */ }
      src.disconnect();
      if (sourceRef.current === src) sourceRef.current = null;
    }
  }, []);

  const playBrowser = useCallback(async (text: string, runId: number, timing?: VoiceTiming) => {
    if (runId !== runIdRef.current) return;
    const controller = new AbortController();
    speechRef.current = controller;
    const s = settingsRef.current;
    const result = await speakLocal(text, s.browserVoice, s.rate, controller.signal, () => {
      systemSpeakingRef.current = true;
      timing?.audio();
    });
    systemSpeakingRef.current = false;
    if (speechRef.current === controller) speechRef.current = null;
    if (runId !== runIdRef.current || result === 'stopped') return;
    setSpeechIssue(result === 'done' ? '' : result === 'unavailable'
      ? 'No compatible local voice. Install one or choose another voice in Settings.'
      : 'System speech failed. Your message is in the transcript.');
    return result === 'done';
  }, []);

  // KIM's own voice if it is installed, otherwise the voice built into Windows.
  const kimOrWindows = useCallback(async (text: string, signal: AbortSignal) => {
    const s = settingsRef.current;
    const sound = await kimVoiceOr(
      text,
      () => synthesizeSpeech(text, { voiceId: s.kokoroVoice, speed: s.rate, signal }),
      () => !!localVoice(installedVoices(), '', /[\u0900-\u097f]/.test(text)),
      signal,
    );
    setUsingWindowsVoice(typeof sound === 'string');
    return sound;
  }, []);

  const stopSession = useCallback(() => {
    const previous = conversation.current;
    previewRef.current = null;
    setMetrics(null);
    conversation.current = crypto.randomUUID();
    historyRef.current = [];
    awakeRef.current = 0;
    setAwakeUntil(0);
    void voiceFetch('/v1/ultron/stop', {
      method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ conversation_id: previous }), keepalive: true,
    }).then((response) => {
      if (!response.ok) throw new Error();
    }).catch(() => say({ role: 'system', text: 'Local audio stopped. Could not verify server cancellation.' }));
  }, [say]);

  const interrupt = useCallback(() => {
    runIdRef.current++;
    orbRef.current.tools = 0;
    orbRef.current.effort = 'easy';
    spokeAtRef.current = performance.now(); // keep filtering echo of the cut-off reply
    abortRef.current?.abort();
    abortRef.current = null;
    speechRef.current?.abort();
    speechRef.current = null;
    try {
      sourceRef.current?.stop();
    } catch {
      /* already stopped */
    }
    sourceRef.current = null;
  }, []);

  // ------------------------------------------------------------- conversation
  const respond = useCallback(
    async (text: string, timing?: VoiceTiming) => {
      const runId = ++runIdRef.current;
      setMetrics(null);
      const preview = previewRef.current;
      previewRef.current = null;
      let nextPreview: string | null = null;
      const abort = new AbortController();
      abortRef.current = abort;
      const s = settingsRef.current;
      orbRef.current.effort = 'easy';
      orbRef.current.tools = 0;
      go('thinking');
      say({ role: 'user', text });
      if (LEARN_VOICE.test(text)) setTour(VOICE);

      const messages = [{ role: 'system', content: systemPrompt(s) }, ...historyRef.current, { role: 'user', content: text }];
      // Only complete, tool-free chat belongs in subsequent model requests.
      let modelTurn = false;
      let failed = false;

      // Sentences are voiced as soon as they complete, in order, so speech
      // starts long before the whole reply has been generated.
      const playback = new PreviewPlayback();
      const speech = new OrderedSpeech<string | Blob>(
        abort.signal,
        async (clean, signal) => {
          timing?.preparing();
          return s.engine === 'browser' ? clean : kimOrWindows(clean, signal);
        },
        async (value) => {
          if (runId !== runIdRef.current) throw new Error('Interrupted');
          if (phaseRef.current !== 'speaking') go('speaking');
          if (typeof value === 'string') {
            if (!await playBrowser(value, runId, timing)) throw new Error('Local voice unavailable');
          } else await playKokoro(value, runId, timing);
          if (runId === runIdRef.current) playback.played();
        },
      );
      const speak = (sentence: string) => {
        const clean = cleanForSpeech(sentence, s.creator);
        if (!/[\p{L}\p{N}]/u.test(clean)) return;
        playback.schedule();
        speech.add(clean);
      };

      let full = '';
      let pending = '';
      say({ role: 'ultron', text: '' });
      // Show and voice text as it arrives, one finished sentence at a time.
      const feed = (delta: string) => {
        if (delta.trim()) timing?.text();
        full += delta;
        pending += delta;
        const shown = cleanForSpeech(full, s.creator);
        spokenRef.current = shown;
        setLog((l) => [...l.slice(0, -1), { role: 'ultron', text: shown }]);
        let m: RegExpMatchArray | null;
        while ((m = pending.match(/^([\s\S]*?[.!?…।])(\s+)/))) {
          speak(m[1]);
          pending = pending.slice(m[0].length);
        }
      };
      // All commands, including local-only requests, use the same approval path.
      try {
        const r = await voiceFetch('/v1/ultron/reply/stream', {
          method: 'POST',
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          // events: status frames (effort, tool use) for the orb, mixed into the text
          body: JSON.stringify({ conversation_id: conversation.current, messages, events: true, preview_id: preview, local_only: s.model !== 'gemini' }),
          signal: abort.signal,
        });
        if (!r.ok || !r.body) throw new Error(`brain ${r.status}`);
        const reader = r.body.getReader();
        const dec = new TextDecoder();
        let partial = '';
        const onEvent = (ev: OrbEvent) => {
          if (runId !== runIdRef.current) return;
          const o = orbRef.current;
          if (ev.type === 'approval_preview') {
            nextPreview = ev.id;
          } else if (ev.type === 'chat_complete') modelTurn = true;
          else if (ev.type === 'effort') {
            o.effort = ev.level;
          }
          else if (ev.type === 'tool') o.tools = Math.max(0, o.tools + (ev.phase === 'start' ? 1 : -1));
          else if (ev.type === 'error') { failed = true; orbBeat('errorAt'); }
        };
        for (;;) {
          const { done, value } = await reader.read();
          if (runId !== runIdRef.current) return;
          if (done) {
            if (partial || dec.decode()) throw new Error('Incomplete voice stream');
            break;
          }
          if (nextPreview !== null) throw new Error('Data after approval preview');
          const { text: chunk, events, rest } = splitStatusFrames(partial + dec.decode(value, { stream: true }));
          partial = rest;
          events.forEach(onEvent);
          if (chunk) feed(chunk);
        }
      } catch {
        failed = true;
        if (runId !== runIdRef.current) return;
      } finally {
        if (runId === runIdRef.current) orbRef.current.tools = 0;
      }
      if (!full && runId === runIdRef.current) {
        orbBeat('errorAt');
        setLog((l) => [...l.slice(0, -1), { role: 'system', text: 'KIM could not finish the request. Check the local assistant service.' }]);
      }
      speak(pending);
      const audioMissing = !await speech.finish();

      if (runId !== runIdRef.current) return;
      if (timing && !failed && !audioMissing) setMetrics(timing.result());
      if (s.engine === 'kokoro' && full) {
        setSpeechIssue(audioMissing ? 'Kokoro is unavailable. Your reply is in the transcript.' : '');
      }
      previewRef.current = playback.receipt(nextPreview, !!full.trim() && !failed && !audioMissing);
      if (nextPreview && !previewRef.current) {
        spokeAtRef.current = performance.now();
        orbRef.current.effort = 'easy';
        stopSession();
        say({ role: 'system', text: 'Preview playback incomplete. Ask again before confirming.' });
        abortRef.current = null;
        orbBeat('errorAt');
        return resume();
      }
      if (full.trim() && !failed) {
        orbBeat('doneAt');
      }
      orbRef.current.effort = 'easy';
      // History goes back to the cloud, so store it without the creator's name.
      historyRef.current = rememberTurn(historyRef.current, text, cleanForSpeech(full), modelTurn && !failed && !nextPreview);
      awakeRef.current = Date.now() + FOLLOW_UP_MS;
      spokeAtRef.current = performance.now();
      setAwakeUntil(awakeRef.current);
      abortRef.current = null;
      resume();
    },
    [go, kimOrWindows, orbBeat, playBrowser, playKokoro, resume, say, stopSession],
  );

  /** Speak a server event (fired reminder, morning brief) without asking the model. */
  const announce = useCallback(
    async (text: string) => {
      const runId = ++runIdRef.current;
      const s = settingsRef.current;
      const shown = cleanForSpeech(text, s.creator);
      say({ role: 'ultron', text: shown });
      spokenRef.current = shown;
      go('speaking');
      for (const part of shown.match(/[^.!?…।]+[.!?…।]*\s*/g) || [shown]) {
        if (runId !== runIdRef.current) return;
        if (s.engine !== 'browser') {
          try {
            const sound = await kimOrWindows(part, new AbortController().signal);
            if (runId !== runIdRef.current) return;
            if (typeof sound === 'string') await playBrowser(sound, runId);
            else await playKokoro(sound, runId);
          } catch {
            if (runId === runIdRef.current) setSpeechIssue('Kokoro is unavailable. Your notification is in the transcript.');
            break;
          }
        } else await playBrowser(part, runId);
      }
      if (runId !== runIdRef.current) return;
      spokeAtRef.current = performance.now();
      resume();
    },
    [go, kimOrWindows, playBrowser, playKokoro, resume, say],
  );

  // Reminders and the morning brief. While this page is listening it speaks
  // them and the background desktop app keeps its mic off (no double answers).
  useEffect(() => {
    let active = true;
    const tick = () => {
      // While the setup records your voice the desktop app must not answer it either.
      const listening = streamRef.current || tourRef.current !== null ? 1 : 0;
      const tips = tourRef.current === null && phaseRef.current === 'listening' ? 1 : 0;
      voiceFetch(`/v1/ultron/events?client=hud&listening=${listening}&tips=${tips}`, { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (!active) return;
          if (d?.look === 'humanoid' || d?.look === 'orb') setLookState(d.look);
          // "learn my voice" said to the desktop app: open the voice setup here
          const at = d?.voice_setup_at ?? 0;
          if (voiceSetupSeen.current >= 0 && at > voiceSetupSeen.current) setTour(VOICE);
          voiceSetupSeen.current = at;
          if (d?.suggestion && tourRef.current === null && phaseRef.current === 'listening') {
            say({ role: 'system', text: d.suggestion });
          }
          for (const ev of d?.events ?? []) {
            if (!previewRef.current && !dictating.current && canAnnounceEvent(ev) && (!document.hidden || settingsRef.current.handsFree) && tourRef.current === null
                && capture.beginAnnouncement(phaseRef.current, vadRef.current, awakeRef.current)) {
              void announce(ev.text);
            } else say({ role: 'system', text: ev.text });
            // Confirm transcript handoff only. This cannot prove audible playback.
            if (ev.kind === 'reminder' && ev.receipt) {
              void voiceFetch('/v1/ultron/events/received', {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ receipt: ev.receipt }),
              }).catch(() => undefined);
            }
          }
        })
        .catch(() => undefined);
    };
    tick(); // at once, so the saved look (orb or humanoid) shows on open
    const id = setInterval(tick, 4000);
    return () => { active = false; clearInterval(id); };
  }, [announce, capture, say]);

  const stopMic = useCallback(() => {
    capture.discard();
    micRequest.current?.abort();
    micRequest.current = null;
    setRequestingMic(false);
    streamRef.current = null;
    micAnalyserRef.current = null;
    if (phaseRef.current === 'listening') go('idle');
  }, [capture, go]);

  const shutdown = useCallback(() => {
    stopSession();
    interrupt();
    stopMic();
    void ctxRef.current?.close();
    ctxRef.current = null;
    outAnalyserRef.current = null;
    go('idle');
  }, [go, interrupt, stopMic, stopSession]);

  const beginDictation = useCallback((text: string) => {
    dictating.current = true;
    stopSession();
    interrupt();
    capture.discard();
    setDictation(text);
    setDictationIssue('');
    resume();
  }, [capture, interrupt, resume, stopSession]);

  /** Shared by both ears: filter noise, apply the wake word, then answer. */
  const handleHeard = useCallback(
    async (raw: string, timing: VoiceTiming) => {
      const literal = dictationInput(raw, dictating.current);
      if (literal?.type === 'pause') return shutdown();
      if (literal?.type === 'append') {
        setDictationIssue('');
        setDictation((previous) => previous === null ? null : appendDictation(previous, literal.text));
        return resume();
      }
      let said = raw.trim();
      // Always listening: speaking over Ultron interrupts it (echo of its own
      // voice was already filtered out by the recognizer).
      if (phaseRef.current === 'thinking' || phaseRef.current === 'speaking') {
        if (!settingsRef.current.bargeIn) return;
        interrupt();
      }
      // "stop" / "wait" just silences Ultron (already done above); no reply.
      const stop = () => {
        stopSession();
        return resume();
      };
      if (STOP_WORDS.test(said)) return stop();
      const ignore = (why: string) => {
        if (said) say({ role: 'system', text: `Ignored input (${why}).` });
        resume();
      };
      // Whisper hallucinates short filler on near-silence; ignore it.
      if (said.length < 2 || /^(thank you\.?|you\.?|bye\.?|\.+)$/i.test(said)) return ignore('sounded like noise');
      if (settingsRef.current.wakeWord) {
        const awake = Date.now() < awakeRef.current;
        const command = voiceCommand(said, awake);
        if (command === null) return ignore('say “Hey Kim” first');
        if (!awake) {
          orbBeat('wakeAt');
          if (isTauri() && settingsRef.current.handsFree) void showKim().catch(() => undefined);
        }
        if (!command) {
          awakeRef.current = Date.now() + FOLLOW_UP_MS;
          setAwakeUntil(awakeRef.current);
          return resume();
        }
        if (STOP_WORDS.test(command)) return stop();
        said = command;
      }
      if (requestsMicOff(said)) {
        shutdown();
        say({ role: 'system', text: 'Voice window microphone off. Tray listening is controlled separately.' });
        return;
      }
      const command = dictationInput(said, false);
      if (command?.type === 'start') return beginDictation(command.text);
      await respond(said, timing);
    },
    [beginDictation, interrupt, orbBeat, respond, resume, say, shutdown, stopSession],
  );
  const finishUtterance = useCallback(async () => {
    const run = ++runIdRef.current;
    // Snapshot the original onset before recorder shutdown and local transcription.
    const timing = new VoiceTiming(vadRef.current.belowSince);
    setMetrics(null);
    const onset = vadRef.current.speechStart;
    const playback = spokenRef.current;
    const ended = spokeAtRef.current;
    const approvalStart = previewRef.current ? vadRef.current.recStart : undefined;
    go('thinking');
    const blob = await capture.finish();
    timing.recorded();
    if (run !== runIdRef.current || !streamRef.current) return;
    if (!blob || blob.size < 2000) {
      stopSession();
      say({ role: 'system', text: 'Recording incomplete. Please repeat the request.' });
      return resume();
    }
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const { text, ignored } = await freshTranscript(controller, (signal) =>
        transcribeAudio(blob, 'utterance.webm', signal));
      timing.transcribed();
      if (abortRef.current === controller) abortRef.current = null;
      if (run !== runIdRef.current || !streamRef.current) return;
      if (ignored) {
        if (dictating.current) setDictationIssue('Voice not verified. Please repeat.');
        say({ role: 'system', text: 'Could not verify your voice. Repeat a longer phrase or type your command.' });
        return resume();
      }
      go('listening');
      if (!text?.trim()) return resume();
      const said = filterPlayback(text, playback, onset, ended, approvalStart);
      if (said === null) {
        if (dictating.current) setDictationIssue('Possible speaker echo. Please repeat.');
        say({ role: 'system', text: 'Possible speaker echo. Pause and repeat your request or type it.' });
        return resume();
      }
      await handleHeard(said, timing);
    } catch {
      if (run !== runIdRef.current || !streamRef.current) return;
      if (abortRef.current === controller) abortRef.current = null;
      stopSession();
      orbBeat('errorAt');
      if (dictating.current) setDictationIssue('Transcription failed. Check Whisper and try again.');
      say({ role: 'system', text: 'Local transcription failed. Check Whisper or type your command.' });
      resume();
    }
  }, [capture, go, handleHeard, orbBeat, resume, say, stopSession]);

  const startMic = useCallback(async () => {
    if (micRequest.current) return;
    const controller = new AbortController();
    micRequest.current = controller;
    setRequestingMic(true);
    try {
      await requestMicrophone(controller.signal, async (stream) => {
        await holdMicrophone(controller.signal, claimVoiceInput, () => {
          if (micRequest.current !== controller) return;
          shutdown();
          say({ role: 'system', text: 'Microphone paused. Lost contact with the local KIM service.' });
        });
        if (controller.signal.aborted) return;
        const ctx = ctxRef.current ?? new AudioContext();
        ctxRef.current = ctx;
        await ctx.resume();
        if (controller.signal.aborted) return;
        const mic = ctx.createAnalyser();
        mic.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(mic);
        streamRef.current = stream;
        micAnalyserRef.current = mic;
        vadRef.current.floor = 0.01;
        if (phaseRef.current === 'idle') resume();
      }, () => {
        if (micRequest.current !== controller) return;
        shutdown();
        orbBeat('errorAt');
        if (dictating.current) setDictationIssue('Microphone disconnected. Check the input and resume.');
        say({ role: 'system', text: 'Microphone disconnected or changed. Check your input and start listening again.' });
      });
    } catch (e) {
      if (controller.signal.aborted) return;
      shutdown();
      orbBeat('errorAt');
      if (dictating.current) setDictationIssue('Microphone unavailable. Check device permissions and resume.');
      say({ role: 'system', text: `Microphone unavailable: ${(e as Error).message}` });
    } finally {
      if (micRequest.current === controller) setRequestingMic(false);
    }
  }, [orbBeat, resume, say, shutdown]);

  /** Core / Space: start listening, stop listening, or interrupt a reply. */
  const onCore = useCallback(() => {
    const p = phaseRef.current;
    if (micRequest.current && !streamRef.current) return shutdown();
    if (p === 'thinking' || p === 'speaking') {
      stopSession();
      interrupt();
      resume();
    } else if (micRequest.current) shutdown();
    else void startMic();
  }, [interrupt, resume, shutdown, startMic, stopSession]);

  const sendTyped = (e: React.FormEvent) => {
    e.preventDefault();
    if (dictating.current) return;
    const t = draft.trim();
    if (!t) return;
    setDraft('');
    const literal = dictationInput(t, false);
    if (literal?.type === 'start') {
      beginDictation(literal.text);
      return;
    }
    if (requestsMicOff(t)) {
      shutdown();
      say({ role: 'system', text: 'Voice window microphone off. Tray listening is controlled separately.' });
      return;
    }
    if (abortRef.current || STOP_WORDS.test(t)) stopSession();
    interrupt();
    capture.discard();
    if (STOP_WORDS.test(t)) return resume();
    void respond(t);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (showGuide || dictating.current) return;
      const typing = (e.target as HTMLElement)?.closest('input, textarea, select, button, [role=dialog]');
      if (e.code === 'Space' && !typing) {
        e.preventDefault();
        onCore();
      } else if (e.key === 'Escape') {
        if (showProjects) setShowProjects(false);
        else if (showSettings) setShowSettings(false);
        else if (actions) setActions(null);
        else {
          shutdown();
          navigate('/');
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [actions, navigate, onCore, showGuide, showProjects, showSettings, shutdown]);

  useEffect(() => () => shutdown(), [shutdown]);
  // The setup's sentences start with "Ultron": don't answer them.
  useEffect(() => {
    if (tour !== null) shutdown();
  }, [tour, shutdown]);

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    const loadVoices = () => setVoices(installedVoices());
    loadVoices();
    globalThis.speechSynthesis?.addEventListener('voiceschanged', loadVoices);
    return () => {
      clearInterval(id);
      speechRef.current?.abort();
      globalThis.speechSynthesis?.removeEventListener('voiceschanged', loadVoices);
    };
  }, []);

  useEffect(() => {
    for (const [role, who] of [['user', 'you'], ['ultron', 'kim']] as const) {
      const text = [...log].reverse().find((l) => l.role === role)?.text;
      if (text && wordsRef.current[who]?.text !== text) wordsRef.current[who] = { text, at: performance.now() };
    }
  }, [log]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [log]);

  // Always listening: open the microphone without a click. A few tries, because
  // Windows may still be starting its audio. Turning the mic off stays off.
  useEffect(() => {
    if (!isTauri() || !wantsHandsFree()) return;
    void setBackgroundListening(true).catch(() => undefined);
    let tries = 0;
    let id: ReturnType<typeof setTimeout>;
    const open = () => {
      if (streamRef.current) return;
      void startMic();
      if (++tries < 4) id = setTimeout(open, 5000);
    };
    open();
    return () => clearTimeout(id);
  }, [startMic]);

  const setHandsFree = async (on: boolean) => {
    try {
      await setBackgroundListening(on);
    } catch {
      say({ role: 'system', text: 'Could not change the Windows start-up setting.' });
      return;
    }
    update(on ? { handsFree: true, wakeWord: true } : { handsFree: false });
    if (on && !streamRef.current) void startMic();
  };

  // ------------------------------------------------------- VAD + spectrum loop
  useEffect(() => {
    const canvas = canvasRef.current!;
    const g = canvas.getContext('2d');
    const buf = new Float32Array(1024);
    let spin = 0;
    let lastT = 0;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)');

    const rms = (a: AnalyserNode | null) => {
      if (!a) return 0;
      a.getFloatTimeDomainData(buf);
      let s = 0;
      for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
      return Math.sqrt(s / buf.length);
    };

    let loudSince = 0;
    const frame = (t: number) => {
      const p = phaseRef.current;
      const micLevel = rms(micAnalyserRef.current);

      // Only interrupt on sustained sound. Never treat the interruption as consent.
      if (p === 'speaking' && settingsRef.current.bargeIn && micLevel > Math.max(0.06, vadRef.current.floor * 5)) {
        if (!loudSince) loudSince = t;
        if (t - loudSince > 250) {
          stopSession();
          interrupt();
          resume();
          loudSince = 0;
          return;
        }
      } else loudSince = 0;

      if (p === 'listening' && capture.active) {
        const v = vadRef.current;
        const thr = Math.max(THRESHOLDS[settingsRef.current.sensitivity - 1] ?? 0.018, v.floor * 3);
        if (!v.speech) v.floor = v.floor * 0.98 + Math.min(micLevel, 0.05) * 0.02;
        if (micLevel > thr) {
          v.belowSince = 0;
          if (!v.aboveSince) v.aboveSince = t;
          if (!v.speech && t - v.aboveSince > ONSET_MS) {
            v.speech = true;
            v.speechStart = v.aboveSince;
          }
        } else {
          v.aboveSince = 0;
          if (!v.belowSince) v.belowSince = t;
        }
        if (v.speech && t - v.speechStart >= MAX_UTTERANCE_MS) {
          shutdown();
          say({ role: 'system', text: 'Recording reached 20 seconds. Microphone paused. Repeat a shorter request.' });
        } else if (v.speech && v.belowSince && t - v.belowSince > settingsRef.current.pauseMs) {
          void finishUtterance();
        } else if ((previewRef.current && rotatePreviewRecording(v, spokeAtRef.current, t))
            || (!v.speech && !v.aboveSince && t - v.recStart > IDLE_RECORDER_RESET_MS)) {
          capture.discard();
          startRecorder();
        }
      }

      // Browser voices expose no audio stream, so animate a synthetic level.
      const playback = p === 'speaking' && sourceRef.current ? outAnalyserRef.current : null;
      const speakingLevel = playback
        ? rms(playback) * 4
        : 0.35 + 0.25 * Math.sin(t / 90) * Math.sin(t / 233);
      if (lookRef.current === 'humanoid') {
        const face = faceRef.current;
        if (face && !document.hidden) {
          // rms() just filled buf from playback. Never pass microphone samples.
          const pose = avatarPose(p, desktopPhase.current, playback ? buf : null, systemSpeakingRef.current ? t : null);
          if (face.dataset.state !== pose.state) face.dataset.state = pose.state;
          if (face.dataset.mouth !== pose.mouth) face.dataset.mouth = pose.mouth;
        }
        return;
      }
      const target = p === 'speaking' ? speakingLevel : p === 'listening' ? micLevel * 6 : 0;
      levelRef.current += (Math.min(target, 1) - levelRef.current) * 0.25;
      const lvl = levelRef.current;

      waveRef.current?.style.setProperty('--lvl', lvl.toFixed(3));

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const size = canvas.clientWidth;
      if (canvas.width !== Math.round(size * dpr)) {
        canvas.width = canvas.height = Math.round(size * dpr);
      }
      if (!g || document.hidden) return;
      const o = orbRef.current;
      const state = resolveOrbState({ phase: p, effort: o.effort, tools: o.tools, wakeAt: o.wakeAt, doneAt: o.doneAt, errorAt: o.errorAt, now: t });
      // Busy states turn faster. Reduced motion keeps the shape still.
      const speed = state === 'idle' ? 0.35 : p === 'thinking' ? 2.6 : 1;
      if (lastT && !calm.matches) spin += ((t - lastT) / 1000) * speed;
      lastT = t;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const words: Spoken[] = (['you', 'kim'] as const).flatMap((who) => {
        const heard = wordsRef.current[who];
        if (!heard) return [];
        // While KIM works on a command, your words keep running.
        return [{ who, text: heard.text, age: p === 'thinking' && who === 'you' ? 0 : (t - heard.at) / 1000 }];
      });
      drawCore(g, size, settingsRef.current.design, spin, lvl, words);
    };
    return startFrameLoop(frame);
  }, [capture, finishUtterance, interrupt, resume, say, shutdown, startRecorder, stopSession]);

  // ------------------------------------------------------------------- view
  const design = paletteFor(look, settings.design);
  const otherDesign: Design = settings.design === 'rings' ? 'script' : 'rings';
  const listening = !!streamRef.current && phase !== 'idle';
  const statusText = {
    idle: requestingMic ? 'Waiting for microphone permission' : 'Standby',
    listening:
      settings.wakeWord && now.getTime() >= awakeUntil
        ? 'Listening for “Hey Kim”'
        : settings.wakeWord
          ? `Listening · follow-up ${Math.max(0, Math.ceil((awakeUntil - now.getTime()) / 1000))}s`
          : 'Listening',
    thinking: 'Processing',
    speaking: 'Speaking',
  }[phase];

  return (
    <div className={`jv jv-${phase} jv-look-${look}`} style={{ '--acc': design.accent, '--second': design.second, '--base': design.bg, '--text': design.text, '--muted': design.muted } as React.CSSProperties}>
      {look === 'humanoid' && (
        <div className="jv-humanoid" aria-hidden>
          <KimFace ref={faceRef} />
        </div>
      )}
      <style>{CSS}</style>
      <div className="jv-stars" aria-hidden />
      <div className="jv-grid" aria-hidden />
      {/* Name on every launch */}
      <div className="jv-splash" aria-hidden>
        <LavaLogo size={220} />
        <div className="jv-brand">KIM</div>
      </div>

      <header className="jv-top">
        <div className="jv-id">
          <LavaLogo size={88} />
          <div>
            <div className="jv-brand">KIM</div>
            <div className="jv-sub">{settings.model === 'gemini' ? 'Gemini selected' : 'Local voice'}</div>
          </div>
        </div>
        <div className="jv-top-right">
          <div className="jv-clock" aria-label="Current time">
            <span>{now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
            <small>{now.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}</small>
          </div>
          {look === 'orb' && (
            <button
              className="jv-icon"
              onClick={() => update({ design: otherDesign })}
              aria-label={`Switch design to ${DESIGNS[otherDesign].label}`}
              title={`Switch design to ${DESIGNS[otherDesign].label}`}
            >
              <Shapes size={18} />
            </button>
          )}
          <button className="jv-icon" aria-label="Projects" title="Projects" onClick={() => setShowProjects(true)}>
            <FolderKanban size={18} />
          </button>
          <button className="jv-icon" onClick={openActions} aria-label="Activity log" title="Everything KIM did">
            <History size={18} />
          </button>
          <button className="jv-icon" onClick={() => setShowSettings(true)} aria-label="Settings">
            <Settings2 size={18} />
          </button>
          <button
            className="jv-icon"
            onClick={() => {
              shutdown();
              navigate('/');
            }}
            aria-label="Exit voice mode (Esc)"
          >
            <X size={18} />
          </button>
        </div>
      </header>

      <main className="jv-stage">
        <aside className={`jv-panel jv-log ${folded.log ? 'jv-folded' : ''}`} aria-label="Transcript">
          <button className="jv-fold" onClick={() => fold('log')} aria-expanded={!folded.log}>
            <h2>Transcript</h2><span aria-hidden>{folded.log ? '▸' : '▾'}</span>
          </button>
          <div ref={logRef} className="jv-log-body" aria-live="polite" hidden={folded.log}>
            {!log.some((l) => l.role !== 'system') && <p className="jv-hint">Press Space or tap the core, then speak. You can also type below.</p>}
            {log.map((l, i) => (
              <p key={i} className={`jv-line jv-${l.role}`}>
                <b>{l.role === 'user' ? 'You' : l.role === 'ultron' ? 'KIM' : 'System'}</b>
                {l.text || <span className="jv-dots" aria-label="thinking">···</span>}
              </p>
            ))}
          </div>
        </aside>

        <div className="jv-core-wrap">
          <button className="jv-core" onClick={onCore} aria-label={requestingMic ? 'Cancel microphone request' : phase === 'idle' ? 'Start listening' : phase === 'listening' ? 'Stop listening' : 'Interrupt'}>
            <svg viewBox="0 0 400 400" className="jv-rings" aria-hidden>
              <g className="r1"><circle cx="200" cy="200" r="194" strokeWidth="5" strokeDasharray="1.2 8.95" opacity=".5" /><circle cx="200" cy="200" r="194" strokeWidth="12" strokeDasharray="2 99.55" /></g>
              <path d="M28 122A190 190 0 0 0 28 278M372 122A190 190 0 0 1 372 278" strokeWidth="3" />
              <g className="jv-spin"><circle cx="200" cy="200" r="178" strokeWidth="3" strokeDasharray="120 999" /></g>
            </svg>
            <canvas ref={canvasRef} className="jv-canvas" />
          </button>
          {speechIssue && (
            <div className="jv-diagnostics" role="status">
              <p>{speechIssue}</p>
              {settings.engine === 'kokoro' && localVoice(voices, '', settings.lang === 'hi-IN') && (
                <button type="button" className="jv-reset jv-check-services"
                  onClick={() => {
                    update({ engine: 'browser', browserVoice: '' });
                    setSpeechIssue('');
                  }}>
                  Use local system voice for future replies
                </button>
              )}
            </div>
          )}
          <div ref={waveRef} className="jv-wave" aria-hidden>
            {WAVE.map((height, i) => <i key={i} style={{ '--h': height } as React.CSSProperties} />)}
          </div>
          <div className="jv-status" role="status">
            <span className="jv-dot" />
            {phase === 'listening' && previewRef.current && vadRef.current.recStart < spokeAtRef.current + TAIL_MS
              ? 'Wait for the prompt to clear before confirming' : statusText}
          </div>

        </div>

        <aside className={`jv-panel jv-sys ${folded.sys ? 'jv-folded' : ''}`} aria-label="System status">
          <button className="jv-fold" onClick={() => fold('sys')} aria-expanded={!folded.sys}>
            <h2>System</h2><span aria-hidden>{folded.sys ? '▸' : '▾'}</span>
          </button>
          <div hidden={folded.sys}>
          <dl>
            <dt>Brain</dt>
            <dd>{settings.model === 'gemini' ? 'Gemini · cloud' : 'Ollama · local'}</dd>
            <dt>Ears</dt>
            <dd>Whisper · local</dd>
            <dt>Voice</dt>
            <dd>{settings.engine === 'browser' ? localVoice(voices, settings.browserVoice)?.name.replace(/^Microsoft /, '') || 'Unavailable' : usingWindowsVoice ? 'Windows' : `Kokoro · ${settings.kokoroVoice}`}</dd>
          </dl>
          <button className="jv-reset jv-check-services" onClick={() => void checkServices()} disabled={checking}>
            {checking ? 'Checking…' : 'Check local services'}
          </button>
          <div role="status" className="jv-diagnostics">
            {metrics && (
              <details>
                <summary>Last spoken turn · {metrics.total} ms to audio</summary>
                <p>Silence detection and capture {metrics.endpoint} ms · Whisper request {metrics.whisper} ms</p>
                <p>First reply text {metrics.firstText} ms · Sentence buffering {metrics.sentence} ms</p>
                <p>Voice preparation {metrics.output} ms</p>
                <p>Measured from detected silence to Web Audio scheduling or system speech start. Speaker delay is excluded.</p>
              </details>
            )}
            {diagnostics.map((message) => <p key={message}>{message}</p>)}
          </div>
          </div>
        </aside>
      </main>

      <form className="jv-bar" onSubmit={sendTyped}>
        <button type="button" className={`jv-mic ${listening ? 'on' : ''}`} onClick={micRequest.current ? shutdown : onCore} aria-label={requestingMic ? 'Cancel microphone request' : listening ? 'Stop listening' : 'Start listening'}>
          {phase === 'speaking' || phase === 'thinking' ? <Square size={18} /> : listening ? <Mic size={20} /> : <MicOff size={20} />}
        </button>
        <label className="sr-only" htmlFor="jv-input">Message KIM</label>
        <input id="jv-input" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Type a command…" autoComplete="off" />
        <button type="button" className="jv-guide-open" aria-haspopup="dialog" onClick={() => {
          beginDictation('');
          if (!micRequest.current) void startMic();
        }}>Dictate</button>
        <button type="button" className="jv-guide-open" aria-haspopup="dialog" onClick={() => setShowGuide(true)}>Commands</button>
        <button type="submit" className="jv-icon" aria-label="Send" disabled={!draft.trim()}>
          <Send size={18} />
        </button>
      </form>

      {dictation !== null && (
        <LocalDictation text={dictation} active={requestingMic || listening}
          status={(requestingMic ? 'Waiting for microphone access' : listening
            ? (phase === 'thinking' ? 'Transcribing locally' : 'Listening · Whisper on this PC')
            : 'Microphone paused') + (dictationIssue ? ' · ' + dictationIssue : '')}
          edit={setDictation} pause={shutdown}
          start={() => { setDictationIssue(''); void startMic(); }}
          close={() => { shutdown(); dictating.current = false; setDictation(null); }} />
      )}
      {actions && (
        <div className="jv-scrim" onClick={() => setActions(null)}>
          <aside className="jv-drawer jv-actions" role="dialog" aria-label="Activity log" onClick={(e) => e.stopPropagation()}>
            <div className="jv-drawer-head">
              <h2>Activity</h2>
              <button className="jv-icon" onClick={() => setActions(null)} aria-label="Close activity log">
                <X size={18} />
              </button>
            </div>
            <p className="jv-hint">Every tool KIM used, newest first. Secrets and codes are hidden.</p>
            {actions.length === 0 && <p className="jv-hint">Nothing yet.</p>}
            <ol>
              {actions.map((a, i) => (
                <li key={i}>
                  <div>
                    <b>{a.tool}</b>
                    <time>
                      {new Date(a.ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} · {a.channel}
                    </time>
                  </div>
                  {a.args !== '{}' && <code>{a.args}</code>}
                  <span>{a.result}</span>
                </li>
              ))}
            </ol>
          </aside>
        </div>
      )}

      {tour !== null && <UltronTour key={tour} start={tour} onClose={closeTour} />}
      {showGuide && (
        <VoiceGuide hasDraft={!!draft} close={() => setShowGuide(false)} prepare={(command) => {
          setDraft(command);
          setShowGuide(false);
          requestAnimationFrame(() => document.getElementById('jv-input')?.focus());
        }} />
      )}
      {showProjects && (
        <VoiceProjects hasDraft={!!draft} close={() => setShowProjects(false)} prepare={(command) => {
          setDraft(command);
          setShowProjects(false);
          requestAnimationFrame(() => document.getElementById('jv-input')?.focus());
        }} />
      )}
      {showSettings && (
        <div className="jv-scrim" onClick={() => setShowSettings(false)}>
          <aside className="jv-drawer" role="dialog" aria-label="KIM settings" onClick={(e) => e.stopPropagation()}>
            <div className="jv-drawer-head">
              <h2>Settings</h2>
              <button className="jv-icon" onClick={() => setShowSettings(false)} aria-label="Close settings">
                <X size={18} />
              </button>
            </div>
            <SavedMemories hasDraft={!!draft} prepare={(text) => {
              if (draft) return;
              setDraft(text);
              setShowSettings(false);
              requestAnimationFrame(() => document.getElementById('jv-input')?.focus());
            }} />

            <label>
              Design
              <select value={settings.design} onChange={(e) => update({ design: designOf(e.target.value) })}>
                {(Object.keys(DESIGNS) as Design[]).map((k) => <option key={k} value={k}>{DESIGNS[k].label}</option>)}
              </select>
            </label>

            <label>
              Look
              <select value={look} onChange={(e) => setLook(e.target.value as Look)}>
                <option value="orb">Design</option>
                <option value="humanoid">KIM face (offline, reacts to Kokoro playback)</option>
              </select>
            </label>

            <label>
              Brain
              <select value={settings.model} onChange={(e) => { shutdown(); update({ model: e.target.value as Settings['model'] }); }}>
                <option value="gemini">Gemini direct · send conversation to Google</option>
                <option value="ollama">Local commands and Ollama</option>
              </select>
            </label>

            <p>Speech recognition runs locally with Whisper.</p>
            <label>
              Language you speak
              <select value={settings.lang} onChange={(e) => update({ lang: e.target.value as Settings['lang'] })}>
                <option value="en-IN">English (India)</option>
                <option value="en-GB">English (UK)</option>
                <option value="en-US">English (US)</option>
                <option value="hi-IN">Hindi (KIM replies in Hindi)</option>
              </select>
            </label>

            <label>
              Voice engine
              <select value={settings.engine} onChange={(e) => { setSpeechIssue(''); update({ engine: e.target.value as Settings['engine'] }); }}>
                <option value="browser">Local system voice</option>
                <option value="kokoro">Kokoro (local, ~3 s per sentence)</option>
              </select>
            </label>

            {settings.engine === 'browser' ? (
              <label>
                Voice
                <select value={settings.browserVoice} onChange={(e) => update({ browserVoice: e.target.value })}>
                  <option value="">Auto (best British voice)</option>
                  {voices
                    .filter((v) => /^en/i.test(v.lang))
                    .map((v) => (
                      <option key={v.name} value={v.name}>
                        {v.name.replace(/^Microsoft /, '')} · {v.lang}
                      </option>
                    ))}
                </select>
              </label>
            ) : (
              <label>
                Voice
                <select value={settings.kokoroVoice} onChange={(e) => update({ kokoroVoice: e.target.value })}>
                  {KOKORO_VOICES.map(([id, name]) => (
                    <option key={id} value={id}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            )}

            <label>
              Speaking speed <output>{settings.rate.toFixed(2)}×</output>
              <input type="range" min="0.7" max="1.5" step="0.05" value={settings.rate} onChange={(e) => update({ rate: Number(e.target.value) })} />
            </label>

            <label>
              Replies
              <select value={settings.replyStyle} onChange={(e) => update({ replyStyle: e.target.value as Settings['replyStyle'] })}>
                <option value="short">Short and snappy</option>
                <option value="detailed">Detailed</option>
              </select>
            </label>

            <label>
              KIM calls you
              <input value={settings.callMe} onChange={(e) => update({ callMe: e.target.value })} placeholder="sir" />
            </label>

            <label>
              Created by (stays on this PC)
              <input value={settings.creator} onChange={(e) => update({ creator: e.target.value })} placeholder="Your name" />
            </label>

            <label>
              Pause before KIM answers <output>{(settings.pauseMs / 1000).toFixed(1)} s</output>
              <input type="range" min="800" max="3000" step="100" value={settings.pauseMs} onChange={(e) => update({ pauseMs: Number(e.target.value) })} />
            </label>

            <label className="jv-check">
              <input type="checkbox" checked={settings.bargeIn} onChange={(e) => update({ bargeIn: e.target.checked })} />
              Interrupt KIM by talking over it (best with headphones)
            </label>

            <label>
              Mic sensitivity <output>{['Noisy room', 'Low', 'Normal', 'High', 'Quiet room'][settings.sensitivity - 1]}</output>
              <input type="range" min="1" max="5" step="1" value={settings.sensitivity} onChange={(e) => update({ sensitivity: Number(e.target.value) })} />
            </label>

            {isTauri() && (
              <label className="jv-check">
                <input type="checkbox" checked={settings.handsFree} onChange={(e) => void setHandsFree(e.target.checked)} />
                Always listen for “Hey Kim”: start with Windows and stay in the tray. The microphone stays on.
              </label>
            )}

            <label className="jv-check">
              <input type="checkbox" checked={settings.wakeWord} onChange={(e) => update({ wakeWord: e.target.checked })} />
              Say “Hey Kim” to start (follow-ups within 30 s don’t need it)
            </label>

            <fieldset>
              <legend>Your voice</legend>
              <button className="jv-reset" onClick={() => (setShowSettings(false), setTour(VOICE))}>
                Record or reset my voice
              </button>
            </fieldset>
            <button className="jv-reset" onClick={() => (setShowSettings(false), setTour(0))}>
              Replay the setup tour
            </button>
            <button className="jv-reset" onClick={() => update(DEFAULTS)}>
              Reset to defaults
            </button>
          </aside>
        </div>
      )}
    </div>
  );
}

const CSS = `
.jv{--panel:linear-gradient(160deg,color-mix(in srgb,var(--acc) 11%,transparent),color-mix(in srgb,var(--acc) 2%,transparent) 60%,rgba(0,0,0,.25));--line:color-mix(in srgb,var(--acc) 28%,transparent);
  position:fixed;inset:0;display:flex;flex-direction:column;overflow:hidden;color:var(--text);
  background:radial-gradient(ellipse at 50% 45%,color-mix(in srgb,var(--acc) 16%,var(--base)) 0%,var(--base) 62%,#000 100%);
  font:15px/1.5 "Segoe UI Variable","Segoe UI",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
.jv *{box-sizing:border-box}
.jv-stars{position:absolute;inset:0;pointer-events:none;opacity:.35;
  background-image:radial-gradient(1px 1px at 20px 30px,var(--text),transparent),radial-gradient(1px 1px at 110px 140px,var(--acc),transparent),radial-gradient(1px 1px at 170px 60px,var(--text),transparent);background-size:210px 190px}
.jv-grid{position:absolute;left:-50%;right:-50%;bottom:0;height:34%;pointer-events:none;transform-origin:50% 0;transform:perspective(300px) rotateX(48deg);
  background-image:linear-gradient(color-mix(in srgb,var(--acc) 24%,transparent) 1px,transparent 1px),linear-gradient(90deg,color-mix(in srgb,var(--acc) 18%,transparent) 1px,transparent 1px);
  background-size:52px 30px;mask-image:linear-gradient(transparent,#000 70%)}
.jv-splash{position:fixed;inset:0;z-index:30;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;background:var(--base);pointer-events:none;animation:jv-splash 2.6s ease forwards}
.jv-splash .jv-brand{font-size:34px}
@keyframes jv-splash{0%,75%{opacity:1}100%{opacity:0;visibility:hidden}}
@media (prefers-reduced-motion:reduce){.jv-splash{display:none}}
.jv-top{position:relative;display:flex;justify-content:space-between;align-items:center;padding:8px 24px}
.jv-id{display:flex;gap:14px;align-items:center}
.jv-brand{color:var(--text)!important;font:700 24px/1 "Cascadia Mono",Consolas,ui-monospace,monospace;letter-spacing:.42em;color:var(--acc);text-shadow:0 0 14px color-mix(in srgb,var(--acc) 60%,transparent)}
.jv-sub{margin-top:6px;font:12px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.2em;text-transform:uppercase;color:var(--muted)}
.jv-top-right{display:flex;align-items:center;gap:10px}
.jv-clock{display:flex;flex-direction:column;align-items:flex-end;margin-right:8px;font-family:"Cascadia Mono",Consolas,monospace}
.jv-clock span{font-size:22px;letter-spacing:.06em}
.jv-clock small{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.15em}
.jv-icon{display:grid;place-items:center;width:44px;height:46px;border:0;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);background:color-mix(in srgb,var(--acc) 15%,transparent);color:var(--text);cursor:pointer;transition:background .2s,border-color .2s}
.jv-icon:hover:not(:disabled){background:color-mix(in srgb,var(--acc) 34%,transparent)}
.jv-icon:disabled{opacity:.4;cursor:default}
.jv button:focus-visible,.jv input:focus-visible,.jv select:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.jv .jv-icon:focus-visible,.jv .jv-mic:focus-visible{background:var(--acc);color:#001018}
.jv-stage{position:relative;flex:1;min-height:0;display:grid;grid-template-columns:minmax(240px,1fr) auto minmax(240px,1fr);gap:24px;align-items:center;padding:0 24px}
.jv-panel{align-self:stretch;margin:12px 0;display:flex;flex-direction:column;min-height:0;padding:16px 18px;border:1px solid var(--line);background:var(--panel);backdrop-filter:blur(6px);position:relative;box-shadow:0 0 28px color-mix(in srgb,var(--acc) 12%,transparent),inset 0 0 34px color-mix(in srgb,var(--acc) 7%,transparent);clip-path:polygon(16px 0,100% 0,100% calc(100% - 16px),calc(100% - 16px) 100%,0 100%,0 16px)}
.jv-panel::before,.jv-panel::after{content:"";position:absolute;width:70px;height:2px;background:var(--acc);box-shadow:0 0 10px var(--acc)}
.jv-panel::before{top:0;left:16px}
.jv-panel::after{bottom:0;right:16px}
.jv-panel h2{margin:0 0 12px;font:600 12px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.3em;text-transform:uppercase;color:var(--acc)}
.jv-log{max-height:calc(100vh - 190px)}
.jv-log-body{overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding-right:6px;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
.jv-line{margin:0;font-size:15px;line-height:1.55}
.jv-line b{display:block;font:600 11px/1.6 "Cascadia Mono",Consolas,monospace;letter-spacing:.2em;text-transform:uppercase;color:var(--muted)}
.jv-ultron b{color:var(--acc)}
.jv-system{color:#ffb4a8;font-size:13px}
.jv-hint{margin:0;color:var(--muted);font-size:14px}
.jv-dots{animation:jv-blink 1s steps(2) infinite}
.jv-sys{align-self:center;margin:0}
.jv-sub-h{margin-top:18px!important}
.jv-sys .jv-hint{grid-column:1/-1;text-align:left;white-space:normal;font-size:13px}
.jv-sys dl{display:grid;grid-template-columns:auto 1fr;gap:10px 14px;margin:0;font-size:14px}
.jv-sys dt{color:var(--muted);font:12px/1.6 "Cascadia Mono",Consolas,monospace;letter-spacing:.12em;text-transform:uppercase}
.jv-sys dd{margin:0;text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-check-services{margin-top:16px;width:100%}
.jv-diagnostics{max-height:24vh;overflow:auto;font-size:13px;line-height:1.45;color:var(--muted)}
.jv-diagnostics p{margin:10px 0 0}
.jv-core-wrap{display:flex;flex-direction:column;align-items:center;gap:14px}
.jv-core{position:relative;width:min(56vh,46vw,520px);aspect-ratio:1;padding:0;border:0;border-radius:50%;background:none;cursor:pointer}
.jv-rings{position:absolute;inset:0;pointer-events:none;width:100%;height:100%;fill:none;stroke:var(--acc);overflow:visible;filter:drop-shadow(0 0 6px color-mix(in srgb,var(--acc) 55%,transparent))}
.jv-rings g{transform-origin:200px 200px;will-change:transform}
.jv-canvas{position:absolute;inset:6%;width:88%;height:88%}
.jv-wave{--lvl:0;display:flex;align-items:center;gap:3px;height:26px}
.jv-wave i{width:2px;height:100%;background:var(--acc);transform:scaleY(calc(var(--h) * (.25 + var(--lvl) * .75)))}
.jv-wave i:nth-child(even){background:var(--second)}
.jv-humanoid{position:absolute;inset:0;z-index:0;pointer-events:none}
.jv-humanoid .kim-face{position:absolute;top:44%;left:50%;transform:translate(-50%,-50%);height:min(70%,58vw);aspect-ratio:520/560}
.jv-look-humanoid .jv-grid,.jv-look-humanoid .jv-wave{display:none}
.jv-look-humanoid .jv-core{display:none}
.jv-look-humanoid .jv-stage{grid-template-columns:minmax(220px,300px) 1fr minmax(220px,300px)}
.jv-look-humanoid .jv-core-wrap{align-self:end;margin-bottom:6px}
.jv-look-humanoid .jv-log{align-self:start}
.jv-look-humanoid{background:#010304}
.jv-top,.jv-stage,.jv-bar{z-index:1}
.jv-fold{display:flex;justify-content:space-between;align-items:center;width:100%;padding:0;border:0;background:none;color:var(--acc);cursor:pointer;font:inherit}
.jv-fold h2{margin:0!important}
.jv-panel .jv-fold + *{margin-top:12px}
.jv-folded{align-self:start!important;padding:10px 14px}
.r1{animation:jv-rot 120s linear infinite}
.jv-spin{opacity:0;transition:opacity .3s}
.jv-thinking .jv-spin{opacity:1;animation:jv-rot 1.1s linear infinite}
.jv-idle .jv-rings{opacity:.45}
.jv-rings{transition:opacity .4s;opacity:.8}
.jv-status{display:flex;align-items:center;gap:10px;font:600 13px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.35em;text-transform:uppercase;color:var(--acc)}
.jv-live{min-height:1.6em;max-width:min(560px,80vw);margin:0;text-align:center;font-size:17px;color:var(--text);opacity:.9}
.jv-dot{width:8px;height:8px;border-radius:50%;background:var(--acc);box-shadow:0 0 10px var(--acc)}
.jv-listening .jv-dot,.jv-speaking .jv-dot{animation:jv-blink 1.2s ease-in-out infinite}
.jv-bar{position:relative;display:flex;gap:10px;align-items:center;width:min(760px,calc(100% - 32px));margin:0 auto 22px;padding:8px 12px;border:1px solid var(--line);background:var(--panel);backdrop-filter:blur(6px)}
.jv-bar input{flex:1;min-width:0;height:44px;padding:0 12px;border:0;background:transparent;color:var(--text);font:16px/1 inherit}
.jv-bar input::placeholder{color:var(--muted)}
.jv-bar input:focus-visible{outline:none}
.jv-bar:focus-within{border-color:var(--acc)}
.jv-mic{display:grid;place-items:center;width:48px;height:50px;border:0;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);background:color-mix(in srgb,var(--acc) 15%,transparent);color:var(--muted);cursor:pointer;transition:all .2s}
.jv-mic.on{background:var(--acc);color:#001018;border-color:var(--acc);box-shadow:0 0 18px color-mix(in srgb,var(--acc) 60%,transparent)}
.jv-scrim{position:fixed;inset:0;background:rgba(0,0,0,.45);display:flex;justify-content:flex-end;z-index:10;animation:jv-fade .2s ease-out}
.jv-drawer{width:min(380px,100%);height:100%;overflow-y:auto;display:flex;flex-direction:column;gap:18px;padding:20px 22px;background:var(--base);border-left:1px solid var(--line);animation:jv-slide .25s ease-out}
.jv-dictation{margin:auto;padding:24px;width:min(560px,94vw);border:1px solid var(--line);border-radius:18px;background:var(--base);color:var(--text)}
.jv-dictation::backdrop{background:#000a}
.jv-dictation h2,.jv-dictation [role=status]{color:var(--acc)}
.jv-dictation p{margin:10px 0;font-size:14px}
.jv-dictation textarea{width:100%;min-height:32vh;background:var(--base);color:var(--text);padding:12px;line-height:1.5;border:1px solid var(--line);border-radius:10px}
.jv-dictation div{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.jv-dictation button{padding:8px 12px;border:1px solid var(--line);border-radius:10px;color:var(--acc);cursor:pointer}
.jv-dictation button:disabled{opacity:.5;cursor:default}
.jv-guide-open{color:var(--acc);background:transparent;border:0;cursor:pointer;padding:8px 4px;font-size:13px}
.jv-guide{margin:0 0 0 auto;max-height:100%;max-width:100%;color:var(--text);border:0;border-left:1px solid var(--line)}
.jv-guide::backdrop{background:rgba(0,0,0,.6)}
.jv-guide input{color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;font-size:16px}
.jv-guide button:disabled{opacity:.55;cursor:default}
.jv-project{display:grid;gap:6px;overflow-wrap:anywhere}
.jv-project-field{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px}
.jv-project button:disabled{opacity:.55;cursor:default}
.jv-project h3{margin:0 0 4px;font-size:17px}
.jv-project button{padding:10px 12px;background:var(--base);color:var(--text);border:1px solid var(--line);border-radius:10px;text-align:left;cursor:pointer;white-space:normal;overflow-wrap:anywhere}
.jv-project button:hover,.jv-project button:focus-visible{border-color:var(--acc)}
.jv-project small{display:block;color:var(--muted);text-transform:uppercase;letter-spacing:.1em;margin-bottom:4px}
.jv-drawer-head{display:flex;justify-content:space-between;align-items:center}
.jv-actions{width:min(520px,100%)}
.jv-actions ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}
.jv-actions li{display:flex;flex-direction:column;gap:4px;padding:10px 12px;border:1px solid var(--line);border-radius:8px;font-size:13px;line-height:1.45;color:var(--muted);overflow-wrap:anywhere}
.jv-actions li div{display:flex;justify-content:space-between;gap:8px}
.jv-actions b{color:var(--acc);font-weight:600}
.jv-actions time{font-size:12px}
.jv-actions code{font:12px/1.4 "Cascadia Mono",Consolas,monospace;color:var(--text,#cfe)}
.jv-drawer h2{margin:0;font:600 13px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.3em;text-transform:uppercase;color:var(--acc)}
.jv-drawer label,.jv-drawer fieldset{display:flex;flex-direction:column;gap:8px;margin:0;padding:0;border:0;font-size:14px;color:var(--muted)}
.jv-drawer legend{margin-bottom:8px}
.jv-drawer output{float:right;color:var(--text)}
.jv-drawer select,.jv-drawer label>input:not([type]){height:44px;padding:0 10px;border:1px solid var(--line);border-radius:10px;background:var(--base);color:var(--text);font-size:15px}
.jv-drawer input[type=range]{accent-color:var(--acc);height:28px}
.jv-check{flex-direction:row!important;align-items:center;gap:12px!important;min-height:44px;color:var(--text)!important}
.jv-check input{width:20px;height:20px;accent-color:var(--acc)}
.jv-swatches{display:flex;gap:12px}
.jv-swatches button{width:44px;height:44px;border-radius:50%;border:2px solid transparent;background:var(--sw);cursor:pointer;box-shadow:0 0 12px color-mix(in srgb,var(--sw) 50%,transparent)}
.jv-swatches button.on{border-color:#fff}
.jv-reset{height:44px;border:1px solid var(--line);border-radius:10px;background:transparent;color:var(--muted);cursor:pointer}
.jv-reset:hover{color:var(--text);border-color:var(--acc)}
.jv-tour-scrim{justify-content:center;align-items:center;z-index:20;background:rgba(0,0,0,.6)}
.jv-tour{width:min(560px,calc(100% - 32px));max-height:calc(100% - 48px);overflow-y:auto;gap:12px;padding:24px 28px;font-size:15px;line-height:1.55;color:var(--text)}
.jv-tour h2{margin:0;font:600 15px/1.2 "Cascadia Mono",Consolas,monospace;letter-spacing:.25em;text-transform:uppercase;color:var(--acc)}
.jv-tour p,.jv-tour ul{margin:0;color:var(--muted)}
.jv-tour ul{padding-left:20px;display:flex;flex-direction:column;gap:6px}
.jv-tour b{color:var(--text)}
.jv-tour kbd{padding:1px 6px;border:1px solid var(--line);border-radius:4px;font:12px "Cascadia Mono",Consolas,monospace}
.jv-tour-dots{display:flex;gap:6px}
.jv-tour-dots span{width:24px;height:4px;border-radius:2px;background:var(--line)}
.jv-tour-dots .done{background:color-mix(in srgb,var(--acc) 50%,transparent)}
.jv-tour-dots .on{background:var(--acc)}
.jv-tour-count{color:var(--muted);font-size:12px;letter-spacing:.08em}
.jv-tour-foot{display:flex;gap:10px;margin-top:8px}
.jv-tour-foot span{flex:1}
.jv-tour .jv-reset{padding:0 18px}
.jv-go{border-color:var(--acc)!important;color:var(--text)!important;background:color-mix(in srgb,var(--acc) 18%,transparent)!important}
.jv-go:disabled{opacity:.4;cursor:default}
.jv-skills{margin:0;display:flex;flex-direction:column;gap:8px}
.jv-skills div{display:grid;grid-template-columns:130px 1fr;gap:12px}
.jv-skills dt{color:var(--acc);font:600 12px/1.6 "Cascadia Mono",Consolas,monospace;letter-spacing:.06em;text-transform:uppercase}
.jv-skills dd{margin:0;color:var(--muted);font-size:14px;line-height:1.45}
.jv-skills small{display:block;color:var(--text);font-size:13px}
.jv-voice{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.jv-voice li{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:10px}
.jv-voice li.next{border-color:color-mix(in srgb,var(--acc) 60%,transparent)}
.jv-voice li.rec{border-color:var(--acc);box-shadow:0 0 16px color-mix(in srgb,var(--acc) 35%,transparent)}
.jv-voice li.ok .jv-icon{color:#4ade80}
.jv-voice-line{flex:1;min-width:0;color:var(--text)}
.jv-voice-rec{width:100%;color:var(--acc);animation:jv-blink 1s infinite}
.jv-voice-actions{display:flex;gap:10px}
.jv-voice-status{min-height:1.5em;color:var(--text)!important}
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@keyframes jv-rot{to{transform:rotate(360deg)}}
@keyframes jv-blink{50%{opacity:.35}}
@keyframes jv-fade{from{opacity:0}}
@keyframes jv-slide{from{transform:translateX(30px);opacity:0}}
@media (max-width:1023px){
  .jv-stage{grid-template-columns:1fr;grid-template-rows:auto 1fr;padding:0 16px;gap:8px}
  .jv-sys{display:none}
  .jv-log{order:2;max-height:28vh;margin:0}
  .jv-core{width:min(70vw,46vh)}
  .jv-clock{display:none}
}
@media (prefers-reduced-motion:reduce){
  .jv-rings g,.jv-dots,.jv-dot{animation:none!important}
  .jv-scrim,.jv-drawer{animation:none}
}
`;
