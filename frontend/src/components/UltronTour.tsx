import { voiceFetch } from '../lib/localVoice';
import { useEffect, useRef, useState } from 'react';
import { Check, Mic, Square } from 'lucide-react';
import { authHeaders } from '../lib/api';

/** First-run tour of the Ultron window; step VOICE records the owner's voiceprint. */
export const VOICE = 4;
const MAX_MS = 10000;

type Clip = { blob: Blob; secs: number };
type Voice = { lines: string[]; enrolled: boolean } | null;

// What Ultron can do, grouped, with something to say for each (matches its tools).
const SKILLS: Array<[string, string, string]> = [
  ['Reminders', 'Review the time before confirming', '“Hey Kim, remind me in ten minutes to stretch”'],
  ['Your PC', 'Check current CPU, memory and disk usage', '“Hey Kim, check my laptop health”'],
  ['Memory', 'Save a fact after confirmation and review it in Settings', '“Hey Kim, remember that I live in Pune”'],
  ['Goals', 'Track your progress and next steps', '“Hey Kim, add a goal to learn Spanish”'],
  ['Voice modes', 'Change the tone and available tools for this session', '“Hey Kim, switch to secretary mode”'],
  ['Morning brief', 'Hear your upcoming reminders and active goals', '“Hey Kim, read my morning brief”'],
];

export function UltronTour({ start, onClose }: { start: number; onClose: () => void }) {
  const [step, setStep] = useState(start);
  const [voice, setVoice] = useState<Voice>(null);
  useEffect(() => {
    voiceFetch('/v1/ultron/voice', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setVoice(d))
      .catch(() => undefined);
  }, []);
  const steps = ['Welcome', 'Talking', 'What I can do', 'Your screen', 'Your voice', 'Ready'];
  const last = step === steps.length - 1;
  // Skipping or finishing without a voiceprint still asks for one (it's what keeps
  // Ultron from obeying its own voice, videos and other people). "Later" on that step closes.
  const close = () => (voice && !voice.enrolled && step !== VOICE ? setStep(VOICE) : onClose());
  return (
    <div className="jv-scrim jv-tour-scrim">
      <section className="jv-panel jv-tour" role="dialog" aria-modal="true" aria-label={`Setup: ${steps[step]}`}>
        <div className="jv-tour-dots" aria-hidden>
          {steps.map((s, i) => <span key={s} className={i === step ? 'on' : i < step ? 'done' : ''} />)}
        </div>
        <small className="jv-tour-count">Step {step + 1} of {steps.length} · {steps[step]}</small>
        {step === 0 && (
          <>
            <h2>I'm KIM</h2>
            <p>Use local commands for reminders, goals and system health. Chat with Ollama on this PC or choose Gemini in Settings to send chat text to Google.</p>
            <p>Whisper processes speech locally. You can save a voiceprint on this PC to help filter out other speakers. Voice matching can make mistakes.</p>
          </>
        )}
        {step === 1 && (
          <>
            <h2>Talking to me</h2>
            <ul>
              <li>Start with <b>“Hey Kim”</b>, then ask. For 30 seconds after I answer, just keep talking.</li>
              <li>Press <kbd>Space</kbd> or click the orb to turn listening on and off.</li>
              <li>Press Space during a reply to interrupt it.</li>
              <li>Prefer typing? Use the box at the bottom.</li>
              <li>Review each proposed change before saying <b>“yes”</b> or <b>“cancel”</b>.</li>
            </ul>
          </>
        )}
        {step === 2 && (
          <>
            <h2>What I can do</h2>
            <dl className="jv-skills">
              {SKILLS.map(([name, what, ex]) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>{what}<small>{ex}</small></dd>
                </div>
              ))}
            </dl>
          </>
        )}
        {step === 3 && (
          <>
            <h2>Your screen</h2>
            <ul>
              <li><b>Left:</b> the transcript of what we said.</li>
              <li><b>Right:</b> System (CPU, memory, graphics, brain speed), Now (what I'm doing) and Self test.</li>
              <li>Click a card's title to fold it away.</li>
              <li><b>Top right:</b> everything I did, and Settings. Settings can reset your voice and replay this tour.</li>
            </ul>
          </>
        )}
        {step === VOICE && <VoiceSetup voice={voice} setVoice={setVoice} />}
        {last && (
          <>
            <h2>You're set</h2>
            <p>Try saying:</p>
            <ul>
              <li>“Hey Kim, what time is it?”</li>
              <li>“Hey Kim, what can you do offline?”</li>
              <li>“Hey Kim, remind me in ten minutes to stretch.”</li>
            </ul>
            <p>Press <kbd>Space</kbd> to start listening.</p>
          </>
        )}
        <footer className="jv-tour-foot">
          {!last && <button className="jv-reset" onClick={step === VOICE ? onClose : close}>{step === VOICE ? 'Later' : 'Skip setup'}</button>}
          <span />
          {step > 0 && <button className="jv-reset" onClick={() => setStep(step - 1)}>Back</button>}
          <button className="jv-reset jv-go" onClick={() => (last ? close() : setStep(step + 1))} autoFocus>
            {last ? 'Finish' : 'Next'}
          </button>
        </footer>
      </section>
    </div>
  );
}

function VoiceSetup({ voice, setVoice }: { voice: Voice; setVoice: (v: Voice) => void }) {
  const lines = voice?.lines ?? [];
  const enrolled = !!voice?.enrolled;
  const setEnrolled = (e: boolean) => setVoice({ lines, enrolled: e });
  const [clips, setClips] = useState<(Clip | null)[]>([null, null, null]);
  const [rec, setRec] = useState<number | null>(null); // line being recorded
  const [secs, setSecs] = useState(0);
  const [status, setStatus] = useState('');
  const recRef = useRef<{ r: MediaRecorder; stream: MediaStream; t0: number; timer: number } | null>(null);

  useEffect(() => () => recRef.current?.stream.getTracks().forEach((t) => t.stop()), []);

  const stop = () => recRef.current?.r.state === 'recording' && recRef.current.r.stop();

  const record = async (i: number) => {
    if (rec !== null) return stop();
    setStatus('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const r = new MediaRecorder(stream);
      const parts: Blob[] = [];
      r.ondataavailable = (e) => e.data.size && parts.push(e.data);
      const t0 = performance.now();
      r.onstop = () => {
        clearInterval(recRef.current?.timer);
        stream.getTracks().forEach((t) => t.stop());
        const s = (performance.now() - t0) / 1000;
        recRef.current = null;
        setRec(null);
        if (s < 1.5) return setStatus('That was too short. Press record, read the whole sentence, then stop.');
        setClips((c) => c.map((x, j) => (j === i ? { blob: new Blob(parts, { type: r.mimeType }), secs: s } : x)));
      };
      r.start();
      const timer = window.setInterval(() => {
        const ms = performance.now() - t0;
        setSecs(ms / 1000);
        if (ms > MAX_MS) r.stop();
      }, 100);
      recRef.current = { r, stream, t0, timer };
      setSecs(0);
      setRec(i);
    } catch (e) {
      setStatus(`Microphone unavailable: ${(e as Error).message}`);
    }
  };

  const save = async () => {
    if (!window.confirm(enrolled ? 'Replace your saved voiceprint on this PC?' : 'Save your voiceprint on this PC?')) return;
    const form = new FormData();
    clips.forEach((c, i) => c && form.append(`clip${i}`, c.blob, `clip${i}.webm`));
    setStatus('Learning your voice…');
    try {
      const r = await voiceFetch('/v1/ultron/voice', { method: 'POST', headers: authHeaders(), body: form });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `error ${r.status}`);
      setEnrolled(true);
      setClips([null, null, null]);
      setStatus('Voiceprint saved. KIM will check incoming speech against it.');
    } catch (e) {
      setStatus(`Couldn't save it: ${(e as Error).message}`);
    }
  };

  const forget = async () => {
    const conversation_id = crypto.randomUUID();
    const request = async (content: string) => {
      const response = await voiceFetch('/v1/ultron/reply', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ conversation_id, messages: [{ role: 'user', content }], local_only: true }),
      });
      if (!response.ok) throw new Error();
      return response.json();
    };
    try {
      const preview = await request('Reset my voice');
      if (!preview.draft_pending) return setStatus(preview.text);
      const result = await request(window.confirm(preview.text) ? 'yes' : 'cancel');
      const check = await voiceFetch('/v1/ultron/voice', { headers: authHeaders() });
      if (!check.ok) throw new Error();
      setVoice(await check.json());
      setStatus(result.text);
    } catch {
      setStatus('Could not verify your voiceprint status. Reopen Settings to check.');
    }
  };

  const next = clips.findIndex((c) => !c);
  return (
    <>
      <h2>Your voice</h2>
      <p>
        {enrolled
          ? 'I already know your voice. Record again to replace it.'
          : 'Read each sentence out loud in your normal voice. I use them to tell you apart from my own voice, videos and other people.'}
      </p>
      <ol className="jv-voice">
        {(lines.length ? lines : ['…', '…', '…']).map((line, i) => (
          <li key={i} className={rec === i ? 'rec' : clips[i] ? 'ok' : i === next ? 'next' : ''}>
            <span className="jv-voice-line">“{line}”</span>
            <button
              className="jv-icon"
              onClick={() => void record(i)}
              disabled={!lines.length || (rec !== null && rec !== i)}
              aria-label={rec === i ? 'Stop recording' : clips[i] ? 'Record again' : 'Record'}
            >
              {rec === i ? <Square size={16} /> : clips[i] ? <Check size={16} /> : <Mic size={16} />}
            </button>
            {rec === i && <small className="jv-voice-rec">● Recording {secs.toFixed(1)} s · click to stop</small>}
          </li>
        ))}
      </ol>
      <div className="jv-voice-actions">
        <button className="jv-reset jv-go" onClick={() => void save()} disabled={next !== -1 || rec !== null}>
          Save as my voice
        </button>
        {enrolled && <button className="jv-reset" onClick={() => void forget()}>Reset my voice</button>}
      </div>
      <p className="jv-voice-status" role="status">{status}</p>
    </>
  );
}
