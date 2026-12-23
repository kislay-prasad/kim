export type VoicePhase = 'idle' | 'listening' | 'speaking' | 'thinking';
export type Mouth = 'rest' | 'narrow' | 'round' | 'open';

// Classify the most recent playback window only. No microphone or stored audio.
// Energy drives jaw travel. High zero-crossing rates suggest frication.
export function mouthPose(samples: Float32Array): Mouth {
  let energy = 0, crossings = 0;
  for (let i = 0; i < samples.length; i++) {
    const sample = samples[i];
    energy += sample * sample;
    if (i && (sample < 0) !== (samples[i - 1] < 0)) crossings++;
  }
  const rms = Math.sqrt(energy / samples.length);
  if (!Number.isFinite(rms) || rms < 0.012) return 'rest';
  if (crossings / samples.length > 0.14) return 'narrow';
  return rms > 0.085 ? 'open' : 'round';
}

// The Windows voice plays outside the page, so its mouth follows a syllable rhythm.
const SYLLABLES: Mouth[] = ['open', 'narrow', 'round', 'open', 'rest', 'round', 'narrow', 'rest'];

export function avatarPose(
  phase: VoicePhase, desktop: VoicePhase, output: Float32Array | null, systemVoiceMs: number | null = null,
) {
  let mouth: Mouth = 'rest';
  if (phase === 'speaking' && output) mouth = mouthPose(output);
  else if (phase === 'speaking' && systemVoiceMs !== null) {
    mouth = SYLLABLES[Math.floor(systemVoiceMs / 110) % SYLLABLES.length];
  }
  return { state: phase === 'idle' ? desktop : phase, mouth };
}
