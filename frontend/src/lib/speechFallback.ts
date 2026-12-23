/** KIM's own voice, or the words themselves for the Windows voice to say. */
export async function kimVoiceOr(
  text: string,
  synthesize: () => Promise<Blob | null>,
  hasLocalVoice: () => boolean,
  signal: AbortSignal,
): Promise<Blob | string> {
  try {
    const sound = await synthesize();
    if (sound) return sound;
    throw new Error('No voice audio');
  } catch (error) {
    if (signal.aborted || !hasLocalVoice()) throw error;
    return text;
  }
}
