import { useEffect } from 'react';
import { toast } from 'sonner';
import { deliverAlerts } from '../lib/commands';

function beep() {
  try {
    const audio = new AudioContext();
    for (let i = 0; i < 3; i++) {
      const tone = audio.createOscillator();
      tone.frequency.value = 880;
      tone.connect(audio.destination);
      tone.start(audio.currentTime + i * 0.4);
      tone.stop(audio.currentTime + i * 0.4 + 0.2);
    }
    setTimeout(() => void audio.close(), 2000);
  } catch {
    // No audio device: the notice on screen remains.
  }
}

function notify(text: string) {
  toast(text, { duration: Infinity, closeButton: true });
  beep();
  // A toast is invisible when the window is minimised.
  if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
    new Notification('KIM', { body: text });
  }
}

export function Alerts() {
  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      void Notification.requestPermission();
    }
    const id = setInterval(() => void deliverAlerts(notify), 2000);
    return () => clearInterval(id);
  }, []);
  return null;
}
