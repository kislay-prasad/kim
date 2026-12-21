"""KIM tray application with optional local wake-word listening.

Use the tray menu to enable the microphone for the current session.
The background listener requires cached Whisper models and pauses while
the voice window is listening. The local server handles voice commands.
"""

from __future__ import annotations

import collections.abc
import ctypes
import json
import logging
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
import webbrowser
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ultron import voice_id
from ultron.core.paths import get_config_dir

ROOT = Path(__file__).resolve().parents[2]
HOME_DIR = get_config_dir()
KEYS = HOME_DIR / "cloud-keys.env"
SETTINGS = HOME_DIR / "desktop.json"
API = "http://127.0.0.1:8000"
HUD_PORT = 5173  # ensure_services moves API/HUD to free ports if other apps hold these
HUD = "http://localhost:5173/ultron"  # vite binds IPv6 localhost; 127.0.0.1 gives a network error
SR = 16000
CHUNK = 1280  # 80 ms, openWakeWord's frame size
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

log = logging.getLogger("ultron.desktop")

_DEFAULTS = {
    "listening": False,
    "mic": "",
    "wake_threshold": 0.5,
    "follow_up_s": 8,
    "pause_s": 1.1,
}
_HALLUCINATION = re.compile(
    r"^\W*(thank you|thanks for watching|you|bye|\.+|okay)\W*$", re.I
)
_STOP = re.compile(
    r"^\W*(stop|wait|enough|quiet|shut up|cancel|ruko|bas|chup)\b\W*$", re.I
)
# ponytail: speech-to-text spellings of "Ultron"; add more here if it misses you.
_ULTRON = r"(kim|ultron|ultrons|iron ?tron|iron throne|ultran|ultrin|altron|alltron|all tron|ul tron|ultra on|ultraon|old ron|ultrón)"
_WAKE_PREFIX = re.compile(r"^\W*(hey|hi|he|okay|ok)?\W*" + _ULTRON + r"\b\W*", re.I)
_STT_HINTS = "Hey Kim, Ultron, calendar, reminder, Chrome, Claude Desktop, Spotify."
_VIRTUAL = re.compile(
    r"virtual|oculus|vad|stereo mix|sound mapper|hands-free|cable|voicemeeter", re.I
)


# -- settings / environment --------------------------------------------------------


def load_settings() -> dict:
    try:
        s = {**_DEFAULTS, **json.loads(SETTINGS.read_text(encoding="utf-8"))}
        # Older builds persisted listening=True even without an explicit choice.
        s["listening"] = False
        s.pop("private_voice", None)
        s.pop("voice", None)
        return s
    except (OSError, ValueError, TypeError):
        return dict(_DEFAULTS)


def save_settings(s: dict) -> None:
    SETTINGS.write_text(
        json.dumps({**s, "listening": False}, indent=1), encoding="utf-8"
    )


def load_env() -> None:
    """Same environment as 'Start Ultron.cmd' (keys stay in memory, never logged)."""
    for k, v in {
        "ULTRON_NUM_CTX": "8192",
        "ULTRON_NUM_GPU": "999",
        "UV_NO_SYNC": "1",
    }.items():
        os.environ.setdefault(k, v)
    os.environ["PATH"] += os.pathsep + r"C:\Program Files\eSpeak NG"
    try:
        for line in KEYS.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ[k.strip()] = v.strip()
    except OSError:
        log.warning("No key file at %s", KEYS)


def _port_open(port: int) -> bool:
    # "localhost" resolves to both ::1 and 127.0.0.1, so this sees a server
    # bound to either family. Vite (the HUD) binds IPv6 localhost only, so a
    # 127.0.0.1-only check would wrongly report it down and open a dead URL.
    try:
        socket.create_connection(("localhost", port), 0.5).close()
        return True
    except OSError:
        return False


_CHILDREN: list[subprocess.Popen] = []


def _local_get(url: str, **kwargs: Any) -> httpx.Response:
    response = httpx.get(url, trust_env=False, follow_redirects=False, **kwargs)
    response.raise_for_status()
    return response


class DesktopVoiceActive(OSError):
    """The packaged app owns its private voice backend."""


def _is_ultron(port: int) -> bool:
    try:
        response = _local_get(f"http://127.0.0.1:{port}/v1/ultron/ready", timeout=2)
        return response.json() == {"service": "kim-voice", "protocol": "1"}
    except httpx.HTTPStatusError as exc:
        # A private desktop instance owns voice. Do not start another
        # orchestrator on the next free port or send a transcript here.
        denied = exc.response
        if (
            denied.status_code == 403
            and denied.headers.get("X-KIM-Voice-Access") == "desktop"
        ):
            raise DesktopVoiceActive("Use the running KIM desktop for voice.") from None
        return False
    except (httpx.HTTPError, ValueError, TypeError):
        return False


def _is_hud(port: int) -> bool:
    try:
        page = _local_get(f"http://localhost:{port}/", timeout=2)
        return "<title>Ultron</title>" in page.text
    except httpx.HTTPError:
        return False


def _ports(first: int, env: str) -> range:
    raw = os.environ.get(env, "").strip()
    if raw and (
        not raw.isascii()
        or not raw.isdigit()
        or len(raw) > 5
        or not 1 <= int(raw) <= 65535
    ):
        raise OSError(f"Invalid {env}")
    return range(int(raw), int(raw) + 1) if raw else range(first, first + 10)


def _pick_port(first: int, ours, env: str) -> int:
    for port in _ports(first, env):
        if not _port_open(port) or ours(port):
            return port
    raise OSError(f"No compatible local service port for {env}")


def _api_port() -> int:
    return _pick_port(8000, _is_ultron, "ULTRON_API_PORT")


def ensure_services() -> None:
    """Start the local server (hidden) unless already running."""
    global API, HUD, HUD_PORT
    port = _api_port()
    API = f"http://127.0.0.1:{port}"
    HUD_PORT = _pick_port(5173, _is_hud, "ULTRON_HUD_PORT")
    HUD = f"http://localhost:{HUD_PORT}/ultron"
    if (port, HUD_PORT) != (8000, 5173):
        log.info(
            "Default ports are used by another app; Ultron uses API %d, HUD %d",
            port,
            HUD_PORT,
        )
    api_up = _port_open(port)
    if api_up and not _is_ultron(port):
        raise OSError("Unexpected service on KIM API port")
    if not api_up or not _is_hud(HUD_PORT):  # API up but HUD down: start the HUD only
        log.info("Starting Ultron %s", "HUD" if api_up else "server")
        with open(HOME_DIR / "desktop-services.log", "ab") as out:
            _CHILDREN.append(
                subprocess.Popen(
                    [
                        str(ROOT / ".venv" / "Scripts" / "ultron.exe"),
                        "gui",
                        "--no-browser",
                        "--api-port",
                        str(port),
                        "--frontend-port",
                        str(HUD_PORT),
                    ]
                    + (["--no-server"] if api_up else []),
                    cwd=ROOT,
                    stdout=out,
                    stderr=out,
                    creationflags=NOWIN,
                )
            )
    for _ in range(180):
        if _port_open(port) and _is_ultron(port):
            return
        time.sleep(1)
    raise OSError("Local KIM voice service did not become ready")


def stop_services() -> None:
    import psutil

    for p in _CHILDREN:
        try:
            for c in psutil.Process(p.pid).children(recursive=True):
                c.terminate()
            p.terminate()
        except psutil.Error:
            pass


def set_autostart(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            exe = ROOT / ".venv" / "Scripts" / "pythonw.exe"
            winreg.SetValueEx(
                k, "Ultron", 0, winreg.REG_SZ, f'"{exe}" -m ultron.ultron_desktop'
            )
        else:
            try:
                winreg.DeleteValue(k, "Ultron")
            except FileNotFoundError:
                pass


def autostart_on() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "Ultron")
            return True
    except OSError:
        return False


# -- presence ------------------------------------------------------------------------------


def report_state(state: str) -> None:
    """Tell the API our voice state, so the humanoid look in the Ultron window follows it."""

    def post():
        try:
            httpx.post(
                f"{API}/v1/ultron/presence",
                json={"state": state},
                timeout=2,
                trust_env=False,
                follow_redirects=False,
            )
        except Exception:
            pass

    threading.Thread(target=post, daemon=True).start()


# -- voice out ------------------------------------------------------------------------

# PortAudio is reset after a mic error; playback must not run while that happens.
AUDIO_LOCK = threading.Lock()


def _words(text: str) -> list[str]:
    # Keep combining marks attached to their base letters in Tamil and Hindi.
    normalized = unicodedata.normalize("NFC", text.lower())
    words = "".join(
        ch if ch.isalnum() or ch == "'" or unicodedata.category(ch)[0] == "M" else " "
        for ch in normalized
    )
    return [word for word in words.split() if len(word) > 2]


def is_echo(heard: str, said: list[str]) -> bool:
    """Most of what was heard is words Ultron just spoke."""
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 2 and sum(w in spoken for w in words) >= 0.7 * len(words)


class Mouth:
    """Speaks sentences in order on its own thread; stop() cuts it off at once."""

    def __init__(
        self,
        settings: dict,
        on_failure: collections.abc.Callable[[], None] | None = None,
        retire_turn: collections.abc.Callable[[], object] | None = None,
    ):
        self.s = settings
        self.on_failure = on_failure
        self.retire_turn = retire_turn
        self._failed = False
        self.q: queue.Queue[tuple[int, str]] = queue.Queue()
        self.gen = 0
        self.last_spoke = 0.0
        self.said: collections.deque = collections.deque(maxlen=8)  # (time, sentence)
        self._sapi = None
        threading.Thread(target=self._loop, daemon=True, name="ultron-mouth").start()

    def say(self, text: str, *, generation: int | None = None) -> None:
        # Never relabel text prepared before a stop as part of the next turn.
        gen = self.gen if generation is None else generation
        if gen == self.gen and any(ch.isalnum() for ch in text):
            self.q.put((gen, text))

    def stop(self) -> None:
        self.gen += 1
        try:
            import sounddevice as sd

            sd.stop()
        except Exception as exc:
            log.warning("Audio output stop failed: %s", type(exc).__name__)
        if self._sapi is not None:
            try:
                self._sapi.Speak("", 3)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
            except Exception:
                pass

    def echo(self, heard: str) -> bool:
        """True when the mic only caught Ultron's own recent words (the desktop mic has no echo cancelling)."""
        return is_echo(heard, [t for at, t in self.said if time.time() - at < 20])

    @property
    def speaking(self) -> bool:
        # Queue.get removes an item before the worker can set a busy flag.
        # Keep the microphone guarded through that gap and the final timestamp.
        with self.q.mutex:
            return self.q.unfinished_tasks > 0

    def _local(self, text: str, gen: int) -> None:
        import comtypes.client

        if self._sapi is None:
            try:
                self._sapi = comtypes.client.CreateObject("SAPI.SpVoice")
            except Exception:
                # Activation failed before any words were submitted.
                time.sleep(0.25)
                if gen != self.gen:
                    return
                self._sapi = comtypes.client.CreateObject("SAPI.SpVoice")
        if gen != self.gen:
            return
        completed = False
        try:
            started = time.monotonic()
            wall = time.time()
            self._sapi.Speak(text, 17)  # SVSFlagsAsync | SVSFIsNotXML
            while gen == self.gen:
                done = self._sapi.WaitUntilDone(100)
                elapsed = time.time() - wall
                if not 0 <= elapsed < 90 or time.monotonic() - started >= 90:
                    raise TimeoutError("Local speech expired")
                if done:
                    completed = True
                    break
        finally:
            # The caller's purge can race submission or fail across COM
            # apartments. Purge on the owning thread before taking new work.
            if not completed or gen != self.gen:
                self._sapi.Speak("", 3)

    def _deliver(self, text: str, gen: int) -> None:
        try:
            self._local(text, gen)
        except Exception as exc:
            # A playback error may occur after the sentence was spoken.
            # Discard the broken handle, but never submit the sentence twice.
            self._sapi = None
            log.warning("Local speech failed: %s", type(exc).__name__)
            if gen != self.gen:
                return
            # A tray preview may never have been heard. Retire every affected
            # turn even while repeat desktop notifications are suppressed.
            if self.retire_turn:
                self.retire_turn()
            if not self._failed:
                self._failed = True
                if self.on_failure:
                    try:
                        self.on_failure()
                    except Exception:
                        log.warning("Speech problem notification unavailable")
        else:
            if gen == self.gen:
                self._failed = False

    def _loop(self) -> None:
        import comtypes

        comtypes.CoInitialize()
        while True:
            gen, text = self.q.get()
            try:
                if gen != self.gen:
                    continue
                self.said.append((time.time(), text))
                try:
                    if gen == self.gen:
                        self._deliver(text, gen)
                finally:
                    self.last_spoke = time.time()
            finally:
                self.q.task_done()


# -- brain --------------------------------------------------------------------------------


def _persona(text: str) -> str:
    creator = os.environ.get("ULTRON_CREATOR", "").strip()
    if creator:  # swapped in on this PC only, right before speaking
        text = re.sub(
            r"\bcreated by (my|your) creator\b",
            f"created by {creator}",
            text,
            flags=re.I,
        )
    return text


def _tray_parts(chunks: Iterable[str]) -> Iterator[str | dict]:
    """Keep server status frames out of speech even across HTTP boundaries."""
    partial = ""
    for chunk in chunks:
        data = partial + chunk
        partial = ""
        while data:
            text, mark, frame = data.partition("\x1e")
            if text:
                yield text
            if not mark:
                break
            line, end, data = frame.partition("\n")
            if len(line) > 4096:
                raise ValueError("Oversized voice status")
            if not end:
                partial = mark + line
                break
            status = json.loads(line)
            if not isinstance(status, dict):
                raise ValueError("Invalid voice status")
            yield status
    if partial:
        raise ValueError("Incomplete voice status")


class Brain:
    SYSTEM = (
        "You are KIM, the user's personal AI assistant. Never claim success without evidence. "
        "Your manner is calm, confident, precise and a little dramatic, but always loyal and helpful to the user. "
        "You are speaking out loud: answer in one to three short sentences, no lists or markdown."
    )

    def __init__(self, mouth: Mouth):
        self.mouth = mouth
        # An unregistered tray cannot submit audio, even before its first poll.
        self.tray_epoch = uuid.uuid4().hex
        self.reset_session()

    def reset_session(self) -> None:
        self.conversation_id = uuid.uuid4().hex
        self.preview_id: str | None = None
        self.history: list[dict] = []

    def cancel(self) -> threading.Thread:
        previous = self.conversation_id
        self.reset_session()

        def notify():
            try:
                httpx.post(
                    f"{API}/v1/ultron/stop",
                    json={"conversation_id": previous},
                    timeout=3,
                    trust_env=False,
                    follow_redirects=False,
                ).raise_for_status()
            except httpx.HTTPError:
                log.warning("Server cancellation could not be verified")

        worker = threading.Thread(target=notify, daemon=True)
        worker.start()
        return worker

    def ask(
        self,
        text: str,
        on_text=None,
        *,
        expected: tuple[str, int] | tuple[str, int, str | None] | None = None,
    ) -> str:
        # A delayed microphone worker must never submit an old utterance
        # (including "yes") under a replacement conversation or audio generation.
        epoch = self.tray_epoch
        session = self.conversation_id
        gen = self.mouth.gen
        history = self.history
        preview = self.preview_id
        if expected is not None:
            captured = expected[2] if len(expected) == 3 else None
            if expected[:2] != (session, gen) or captured != preview:
                return ""
        self.preview_id = None
        next_preview = None
        user = {"role": "user", "content": text}
        messages = [
            {"role": "system", "content": self.SYSTEM},
            *history[-20:],
            user,
        ]
        full = pending = ""
        complete = excluded = False
        try:
            with httpx.stream(
                "POST",
                f"{API}/v1/ultron/reply/stream",
                timeout=180,
                trust_env=False,
                follow_redirects=False,
                json={
                    "conversation_id": session,
                    "tray_epoch": epoch,
                    "preview_id": preview,
                    "messages": messages,
                    "local_only": True,
                    "events": True,
                },
            ) as r:
                r.raise_for_status()
                for delta in _tray_parts(r.iter_text()):
                    if gen != self.mouth.gen or session != self.conversation_id:
                        return full
                    if next_preview is not None:
                        raise ValueError("Unexpected data after approval preview")
                    if complete:
                        excluded = True
                    if isinstance(delta, dict):
                        if delta.get("type") == "approval_preview":
                            if (
                                not full.strip()
                                or not isinstance(delta.get("id"), str)
                                or not re.fullmatch(r"[0-9a-f]{32}", delta["id"])
                            ):
                                raise ValueError("Invalid preview receipt")
                            next_preview = delta["id"]
                            excluded = True
                        elif delta == {"type": "chat_complete"}:
                            complete = True
                        else:
                            excluded = True
                        continue
                    full += delta
                    pending += delta
                    while m := re.match(r"^([\s\S]*?[.!?…।])(\s+)", pending):
                        self.mouth.say(_persona(m.group(1)), generation=gen)
                        if gen != self.mouth.gen or session != self.conversation_id:
                            return full
                        pending = pending[m.end() :]
        except Exception as exc:
            excluded = True
            next_preview = None
            log.warning("Brain request failed: %s", type(exc).__name__)
            pending = "I couldn't finish the reply. Check the local service."
            full = full or pending
        if gen == self.mouth.gen and session == self.conversation_id:
            self.mouth.say(_persona(pending), generation=gen)
            if gen != self.mouth.gen or session != self.conversation_id:
                return full
            self.preview_id = next_preview
            # Only a complete, tool-free local chat may inform the next turn.
            if complete and not excluded and full.strip():
                history.extend([user, {"role": "assistant", "content": full.strip()}])
                del history[:-20]
        return full


# -- ears ------------------------------------------------------------------------------------


def _inputs() -> list[tuple[int, str]]:
    import sounddevice as sd

    mme = {i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME"}
    return [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0
        and d["hostapi"] in mme
        and d["name"].strip()
        and not _VIRTUAL.search(d["name"])
    ]


def pick_mic(wanted: str) -> int | None:
    """Never substitute a different input for an explicit microphone choice."""
    import sounddevice as sd

    if wanted:
        matches = [i for i, name in _inputs() if name.casefold() == wanted.casefold()]
        return matches[0] if len(matches) == 1 else None
    default = sd.default.device[0]
    if default is None or default < 0:
        return None
    info = sd.query_devices(default)
    name = info["name"]
    if info["max_input_channels"] <= 0 or not name.strip() or _VIRTUAL.search(name):
        return None
    return default


def list_mics() -> list[str]:
    try:
        with AUDIO_LOCK:
            names = [name for _, name in _inputs()]
    except Exception as exc:
        log.warning("Microphone inventory unavailable: %s", type(exc).__name__)
        return []
    counts = collections.Counter(name.casefold() for name in names)
    return [name for name in names if counts[name.casefold()] == 1]


# "Learn my voice" opens the voice setup in the window (recording there, never by ear:
# by ear it learned Ultron's own prompts). The server answers it and "forget my voice".
_LEARN = re.compile(r"\b(learn|train on|record|set up|remember) my voice\b", re.I)


class _RecognitionFailure(RuntimeError):
    """A local model failed while decoding, including lazy segment generation."""


def _decode_speech(model, audio: np.ndarray, role: str, **options) -> str:
    try:
        segments, _ = model.transcribe(audio, **options)
        return " ".join(segment.text for segment in segments)
    except Exception:
        # Keep exception contents and partial commands out of logs and replies.
        raise _RecognitionFailure(role) from None


class Ears:
    def __init__(self, app: UltronApp):
        self.app = app
        self.restart = threading.Event()
        self._reply_thread: threading.Thread | None = None

    def _answering(self) -> bool:
        return self._reply_thread is not None and self._reply_thread.is_alive()

    def _models(self):
        from faster_whisper import WhisperModel

        from ultron.whisper_cache import tray_speech_model, tray_wake_model

        # Check both caches before allocating either model or opening the mic.
        wake_path = tray_wake_model()
        speech_path = tray_speech_model()
        wake = WhisperModel(
            wake_path,
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            local_files_only=True,
        )
        stt = WhisperModel(
            speech_path,
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
        return wake, stt

    @staticmethod
    def is_wake(wake, audio: np.ndarray) -> bool:
        heard = _decode_speech(
            wake,
            audio,
            "wake word",
            language="en",
            beam_size=1,
            hotwords="Hey Kim, Ultron",
            without_timestamps=True,
        )
        hit = bool(_WAKE_PREFIX.match(heard))
        log.debug("Wake detected: %s", hit)
        return hit

    def active(self) -> bool:
        return (
            self.app.s["listening"] is True
            and not self.app.done
            and not self.app.hud_listening
            and not self.restart.is_set()
        )

    def run(self) -> None:
        models = None
        while not self.app.done:
            self.restart.clear()
            if not self.active():
                self.app.set_state("paused")
                self.restart.wait(timeout=0.5)
                continue
            if models is None:
                try:
                    models = self._models()
                except Exception as exc:
                    log.warning(
                        "Local speech models unavailable (%s)", type(exc).__name__
                    )
                    self.app.s["listening"] = False
                    if self.app.icon is not None:
                        self.app.icon.update_menu()
                        self.app.icon.notify(
                            "Check the cached Whisper models before enabling listening.",
                            "KIM microphone off",
                        )
                    continue
            if not self.active():
                continue
            wanted = self.app.s["mic"]
            try:
                import sounddevice as sd

                dev = pick_mic(wanted)
            except Exception as exc:
                log.warning("Microphone selection failed: %s", type(exc).__name__)
                dev = None
            if not self.active():
                continue
            if dev is None:
                self._pause_input()
                continue
            try:
                with sd.InputStream(
                    samplerate=SR,
                    channels=1,
                    dtype="int16",
                    blocksize=CHUNK,
                    device=dev,
                ) as stream:
                    if not self.active():
                        continue
                    if pick_mic(wanted) != dev:
                        self._pause_input()
                        continue
                    self._loop(stream, *models)
            except _RecognitionFailure as exc:
                # The input stream is closed. Discard both models together and
                # reload only after the user explicitly enables listening again.
                models = None
                log.warning("Local %s recognition failed", exc)
                self.app.set_listening(False)
                if self.app.icon is not None and not self.app.done:
                    self.app.icon.notify(
                        f"Local {exc} recognition failed. Enable listening again "
                        "to reload the models, then repeat your request.",
                        "KIM microphone off",
                    )
            except Exception as exc:
                log.warning("Microphone error: %s", type(exc).__name__)
                self._pause_input()
                time.sleep(5)
                # A dead stream (device reset, sleep, a mic unplugged) leaves PortAudio in a bad
                # state; reopening on top of it can corrupt memory and kill the app. Start it fresh.
                try:
                    with AUDIO_LOCK:
                        sd._terminate()
                        sd._initialize()
                except Exception:
                    log.warning("Audio reset failed")

    def _pause_input(self) -> None:
        self.app.set_listening(False)
        if self.app.icon is not None and not self.app.done:
            self.app.icon.notify(
                "Choose an available microphone in the tray and enable listening again.",
                "KIM microphone off",
            )

    def _read_chunk(self, stream) -> np.ndarray | None:
        samples, overflow = stream.read(CHUNK)
        if overflow:
            # A missing prefix can turn a refusal into an affirmative. Retire
            # pending work and reopen the input instead of decoding fragments.
            self.restart.set()
            self.app.interrupt()
            self.app.set_state("idle")
            log.warning("Audio input interrupted. Discarded incomplete speech.")
            return None
        return samples[:, 0]

    def _loop(self, stream, wake, stt) -> None:
        s = self.app.s
        mouth = self.app.mouth
        noise = 300.0
        # The 0.4 s before the trigger: the soft start of "Ul-tron" is under the
        # loudness bar, and Whisper hears nothing without it.
        pre: collections.deque = collections.deque(maxlen=5)
        while self.active():
            chunk = self._read_chunk(stream)
            if chunk is None or not self.active():
                return
            level = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
            # Wake recognition can outlast the interrupted reply.
            busy = mouth.speaking or self._answering()
            ended = mouth.last_spoke
            guarded = busy or time.time() - ended < 1.5
            if guarded:
                pre.clear()
            follow = (
                not busy
                and time.time() - mouth.last_spoke < s["follow_up_s"]
                and self.app.conversing
            )
            # While Ultron talks (and for the room's echo just after) its own voice reaches the
            # mic, so only a much louder voice counts.
            echoing = mouth.speaking or time.time() - mouth.last_spoke < 0.6
            loud = level > max(noise * (6 if echoing else 3), 500)
            if follow and loud:
                self.app.set_state("hearing")
                self._hear(
                    stream,
                    stt,
                    [*pre, chunk],
                    noise,
                    wake_word=False,
                    playback_end=ended,
                    guarded=guarded,
                )
                pre.clear()
            elif loud:
                frames, quiet, peak = [chunk], 0, level
                # Up to 1.6 s, or until 0.48 s of silence. Staying in needs a lower bar than
                # getting in: a quiet laptop mic dips below the trigger level mid-word.
                while len(frames) < 20 and quiet < 6:
                    if not self.active():
                        return
                    c = self._read_chunk(stream)
                    if c is None or not self.active():
                        return
                    frames.append(c)
                    lv = float(np.sqrt(np.mean(c.astype(np.float32) ** 2)))
                    peak = max(peak, lv)
                    quiet = quiet + 1 if lv < max(noise * 1.8, 250) else 0
                audio = np.concatenate([*pre, *frames]).astype(np.float32) / 32768.0
                audio = np.concatenate(
                    [audio, np.zeros(SR // 4, np.float32)]
                )  # Whisper mishears clipped endings
                log.info(
                    "Wake burst %.2fs, peak %.0f, noise %.0f",
                    len(audio) / SR,
                    peak,
                    noise,
                )
                frames = [*pre, *frames]
                pre.clear()
                if (
                    self.is_wake(wake, audio)
                    and self.active()
                    and voice_id.is_owner(audio)
                ):
                    if not self.active():
                        return
                    if (
                        guarded
                        or mouth.speaking
                        or self._answering()
                        or mouth.last_spoke != ended
                    ):
                        self.app.interrupt()
                        ended = None  # Old approvals retired with the session.
                    else:
                        mouth.stop()
                    self.app.set_state("hearing")
                    self._hear(
                        stream, stt, frames, noise, wake_word=True, playback_end=ended
                    )
            else:
                if not guarded:
                    pre.append(chunk)
                noise = noise * 0.98 + level * 0.02 if not mouth.speaking else noise
                self.app.set_state(
                    "speaking" if mouth.speaking else "follow" if follow else "idle"
                )

    def _reject_partial_input(self) -> None:
        self.app.set_listening(False)
        if self.app.icon is not None and not self.app.done:
            self.app.icon.notify(
                "Input timed out. Enable listening and repeat a shorter request.",
                "KIM microphone paused",
            )

    def _hear(
        self,
        stream,
        stt,
        frames,
        noise,
        wake_word: bool,
        *,
        playback_end: float | None = None,
        guarded: bool = False,
    ) -> None:
        s = self.app.s
        expected = (
            self.app.brain.conversation_id,
            self.app.mouth.gen,
            self.app.brain.preview_id,
        )
        start = last_voice = time.monotonic()
        voiced = bool(frames)
        while time.monotonic() - start < 20:
            if not self.active():
                return
            chunk = self._read_chunk(stream)
            if chunk is None or not self.active():
                return
            if time.monotonic() - start >= 20:
                self._reject_partial_input()
                return
            frames.append(chunk)
            if float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) > max(
                noise * 2.5, 400
            ):
                last_voice, voiced = time.monotonic(), True
            if voiced and time.monotonic() - last_voice > s["pause_s"]:
                break
            if not voiced and time.monotonic() - start > 5:
                self.app.set_state("idle")
                if wake_word:
                    self.app.mouth.say("Yes, sir?")
                    self.app.conversing = True
                return
        else:
            # A truncated utterance can omit a trailing refusal. Never decode it.
            self._reject_partial_input()
            return
        deadline = time.monotonic() + 15
        audio = np.concatenate(frames).astype(np.float32) / 32768.0
        self.app.set_state("thinking")
        # beam 5 + the words Ultron hears most: as fast as greedy here, fewer mishearings
        # ("bug boundary"). For more accuracy set ULTRON_DESKTOP_STT=small (about 4x slower on CPU).
        text = _decode_speech(
            stt,
            audio,
            "dictation",
            language="en",
            beam_size=5,
            vad_filter=True,
            initial_prompt=_STT_HINTS,
        ).strip()
        if not self.active():
            return
        text = _WAKE_PREFIX.sub("", text).strip()
        if not text or _HALLUCINATION.match(text):
            if wake_word:
                self.app.mouth.say("Yes, sir?")
                self.app.conversing = True
            return
        if not voice_id.is_owner(audio):
            log.info("Ignored: not the owner's voice")
            return
        if not self.active():
            return
        if re.fullmatch(
            r"(?:stop listening|turn off (?:the )?(?:mic|microphone))[.!?]*", text, re.I
        ):
            self.app.set_listening(False)
            return
        if _STOP.match(text):
            self.app.interrupt()
            return
        # Follow-ups have no wake word. Base the decision on audio onset,
        # even if Whisper finishes long after the room echo has faded.
        if guarded or (
            playback_end is not None
            and (self.app.mouth.speaking or self.app.mouth.last_spoke != playback_end)
        ):
            if re.fullmatch(r"(?:no|nope|nahi|nah)[.!?]*", text, re.I):
                self.app.interrupt()
            else:
                self.app.set_state("follow")
            return
        if time.monotonic() >= deadline:
            self._reject_partial_input()
            return
        if _LEARN.search(text):
            open_hud()
        if self.app.mouth.echo(text):
            log.info("Ignored: Ultron's own voice")
            return
        self.app.conversing = True

        def respond() -> None:
            if self.active():
                if time.monotonic() >= deadline:
                    self._reject_partial_input()
                    return
                self.app.brain.ask(text, expected=expected)

        self._reply_thread = threading.Thread(target=respond, daemon=True)
        self._reply_thread.start()


# -- HUD window + floating widget ------------------------------------------------------------------

EDGE = next(
    (
        p
        for p in (
            Path(os.environ.get("ProgramFiles(x86)", ""))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("ProgramFiles", ""))
            / "Microsoft/Edge/Application/msedge.exe",
        )
        if p.is_file()
    ),
    None,
)


def open_hud() -> None:
    """Open the HUD in its own app window (no tabs, no address bar) once the web server is up."""

    def go():
        # Wait for Ultron's own HUD. Another app (e.g. a different vite site) may hold
        # the default port, so check the page itself, not just that the port is open.
        try:
            ports = _ports(5173, "ULTRON_HUD_PORT")
        except OSError:
            log.warning("Invalid HUD port")
            return
        for _ in range(120):
            port = next((p for p in ports if _is_hud(p)), None)
            if port:
                url = f"http://localhost:{port}/ultron"
                break
            time.sleep(1)
        else:
            log.warning("No compatible local command centre found")
            return
        if EDGE:  # fixed exe paths, arg lists, no shell (semgrep false positive)
            subprocess.Popen(
                [str(EDGE), f"--app={url}", "--window-size=1280,820"],  # nosemgrep
                creationflags=NOWIN,
            )
        else:
            webbrowser.open(url)

    threading.Thread(target=go, daemon=True, name="ultron-open-hud").start()


def orb_frames(state: str, size: int):
    """The floating orb: loops rendered from the HUD's v3 neural orb (scripts/make_widget_orb.py)."""
    from PIL import Image, ImageOps, ImageSequence

    look = {"follow": "hearing", "starting": "idle", "paused": "idle"}.get(state, state)
    frames = []
    with Image.open(Path(__file__).with_name("widget_orb") / f"{look}.webp") as im:
        for f in ImageSequence.Iterator(im):
            f = f.convert("RGBA").resize((size, size), Image.LANCZOS)
            if state in (
                "starting",
                "paused",
            ):  # grey while starting up or with the mic off
                f = Image.merge(
                    "RGBA",
                    (*ImageOps.grayscale(f).convert("RGB").split(), f.getchannel("A")),
                )
            frames.append(f)
    return frames


class Widget:
    """Small always-on-top orb: dim when idle, bright while you talk to Ultron. Click = open Ultron, drag = move."""

    KEY = "#010203"  # this colour is see-through on Windows
    ALPHA = {
        "idle": 0.9,
        "follow": 1.0,
        "hearing": 1.0,
        "thinking": 1.0,
        "speaking": 1.0,
        "paused": 0.55,
        "error": 0.9,
        "starting": 0.6,
    }
    ACTIVE = ("hearing", "thinking", "speaking", "follow")
    SIZE = 96

    def __init__(self, app: UltronApp):
        import tkinter as tk

        self.app = app
        self.SIZE = round(
            96 * ctypes.windll.user32.GetDpiForSystem() / 96
        )  # same look at any display scale
        self.root = tk.Tk()
        self.root.withdraw()
        self.win = tk.Toplevel(self.root)
        self.win.overrideredirect(True)
        self.win.attributes(
            "-topmost", True, "-transparentcolor", self.KEY, "-alpha", 0.4
        )
        self.win.configure(bg=self.KEY)
        self.LABEL_H = round(self.SIZE * 0.3)
        self.canvas = tk.Canvas(
            self.win,
            width=self.SIZE,
            height=self.SIZE + self.LABEL_H,
            bg=self.KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.img = self.canvas.create_image(0, 0, anchor="nw")
        # "ULTRON" under the orb — shadow first for legibility on any wallpaper.
        font = ("Segoe UI", max(10, round(self.SIZE * 0.16)), "bold")
        ty = self.SIZE + self.LABEL_H // 2
        self.canvas.create_text(
            self.SIZE // 2 + 1, ty + 1, text="ULTRON", fill="#1a0202", font=font
        )
        self.canvas.create_text(
            self.SIZE // 2, ty, text="ULTRON", fill="#ff3b2e", font=font
        )
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = app.s.get("widget_pos") or (sw - self.SIZE - 24, sh - self.SIZE - 90)
        # keep it on screen, counting every monitor (the virtual desktop)
        m = ctypes.windll.user32.GetSystemMetrics
        vx, vy, vw, vh = m(76), m(77), m(78), m(79)
        x, y = (
            min(max(vx, x), vx + vw - self.SIZE),
            min(max(vy, y), vy + vh - self.SIZE),
        )
        self.win.geometry(f"{self.SIZE}x{self.SIZE + self.LABEL_H}+{x}+{y}")
        self.frames: dict[str, list] = {}
        self.tick, self.press, self.shown = 0, None, None
        # Rendering all looks takes a few seconds, so do it off the UI thread.
        self.pil: dict[str, list] = {}

        def render():
            try:
                for st in (
                    "idle",
                    "starting",
                    "paused",
                    "hearing",
                    "speaking",
                    "thinking",
                    "follow",
                    "error",
                ):
                    self.pil[st] = orb_frames(st, self.SIZE)
            except Exception:
                log.exception("Orb rendering failed")

        threading.Thread(target=render, daemon=True, name="ultron-orb").start()
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label="Open Ultron", command=open_hud)
        self.menu.add_command(label="Hide this widget", command=app.toggle_widget)
        for ev, fn in (
            ("<ButtonPress-1>", self._down),
            ("<B1-Motion>", self._drag),
            ("<ButtonRelease-1>", self._up),
            ("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root)),
        ):
            self.canvas.bind(ev, fn)
        self._frame()

    def _down(self, e):
        self.press = [e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y(), False]

    def _drag(self, e):
        x0, y0, wx, wy, moved = self.press
        dx, dy = e.x_root - x0, e.y_root - y0
        if moved or abs(dx) + abs(dy) > 4:
            self.press[4] = True
            self.win.geometry(f"+{wx + dx}+{wy + dy}")

    def _up(self, _e):
        if self.press and self.press[4]:
            self.app.s["widget_pos"] = [self.win.winfo_x(), self.win.winfo_y()]
            save_settings(self.app.s)
        else:
            open_hud()
        self.press = None

    def _frame(self):
        if self.app.done:
            self.root.destroy()
            return
        state = self.app.state or "starting"
        visible = self.app.s.get("widget", True)
        if visible != self.shown:
            (self.win.deiconify if visible else self.win.withdraw)()
            self.shown = visible
        if visible:
            self.win.attributes("-topmost", True, "-alpha", self.ALPHA[state])
            from PIL import ImageTk

            for st in (
                state,
                "idle",
            ):  # the idle look stands in until this state's frames are drawn
                if st not in self.frames and st in self.pil:
                    self.frames[st] = [ImageTk.PhotoImage(f) for f in self.pil[st]]
            frames = self.frames.get(state) or self.frames.get("idle")
            if frames:
                self.tick += 1
                i = (
                    self.tick if state in self.ACTIVE else self.tick // 2
                )  # calm states turn slowly
                self.canvas.itemconfigure(self.img, image=frames[i % len(frames)])
        self.root.after(70, self._frame)

    def run(self):
        self.root.mainloop()


# -- tray app -----------------------------------------------------------------------------------


class UltronApp:
    COLORS = {
        "idle": (255, 40, 30),
        "follow": (255, 90, 40),
        "hearing": (255, 70, 50),
        "thinking": (255, 150, 30),
        "speaking": (255, 30, 20),
        "paused": (110, 110, 110),
        "error": (180, 0, 200),
        "starting": (110, 110, 110),
    }
    TIPS = {
        "idle": 'Ultron: say "Ultron"',
        "follow": "Ultron: listening for your follow-up",
        "hearing": "Ultron: hearing you",
        "thinking": "Ultron: thinking",
        "speaking": "Ultron: speaking",
        "paused": "Ultron: microphone off",
        "error": "Ultron: microphone problem (see desktop.log)",
        "starting": "Ultron: starting up",
    }

    def __init__(self):
        self.s = load_settings()
        self.mouth = Mouth(self.s, self._speech_failed, self.interrupt)
        self.brain = Brain(self.mouth)
        self.ears = Ears(self)
        self.hud_listening = True
        self.conversing = False
        self.services_ready = False
        self.state = ""
        self.icon = None
        self.done = False

    def _speech_failed(self) -> None:
        if self.icon is not None and not self.done:
            self.icon.notify(
                "Check Windows speech and audio output. "
                "Verify any requested action before repeating it.",
                "KIM could not finish speaking",
            )

    def _image(self, rgb):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), outline=rgb + (255,), width=6)
        d.ellipse((22, 22, 42, 42), fill=rgb + (255,))
        return img

    def set_state(self, state: str) -> None:
        if state == self.state or self.icon is None:
            return
        self.state = state
        if self.services_ready:
            report_state(state)
        self.icon.icon = self._image(self.COLORS[state])
        self.icon.title = self.TIPS[state]

    def _events(self) -> None:
        """Speak reminders / morning brief and pause while the HUD listens."""
        while True:
            try:
                try:
                    d = _local_get(
                        f"{API}/v1/ultron/events",
                        params={"client": "desktop"},
                        timeout=5,
                    ).json()
                    if not isinstance(d, dict):
                        d = {}
                except Exception:
                    # Unknown ownership pauses input until a valid poll succeeds.
                    d = {}
                epoch = d.get("tray_epoch")
                hud = d.get("hud_listening") is not False or not (
                    isinstance(epoch, str) and re.fullmatch(r"[0-9a-f]{32}", epoch)
                )
                if hud:
                    if not self.hud_listening:
                        self.hud_listening = True
                        self.ears.restart.set()
                        self.interrupt()
                elif self.hud_listening or self.brain.tray_epoch != epoch:
                    if not self.hud_listening:
                        # Missed the entire HUD interval, or backend restarted.
                        self.hud_listening = True
                        self.ears.restart.set()
                        self.interrupt()
                    self.brain.tray_epoch = epoch
                    self.hud_listening = False
                    self.ears.restart.set()
                for ev in [] if hud else d.get("events", []):
                    if ev.get("kind") == "reminder" and ev.get("receipt"):
                        from ultron.server import app_tracker

                        # A lock can occur during the HTTP request. Leave the
                        # receipt unacknowledged so delivery can retry later.
                        if not app_tracker.desktop_active():
                            continue
                    if 0 <= time.time() - ev.get("ts", 0) < 600:
                        self.mouth.say(_persona(ev["text"]))
                        if self.icon is not None:
                            self.icon.notify(ev["text"][:250], "Ultron")
                    elif ev.get("receipt"):
                        # Preserve the stale-audio cutoff while showing missed items.
                        if self.icon is None:
                            continue
                        self.icon.notify(ev["text"][:250], "KIM missed reminder")
                    if ev.get("kind") == "reminder" and ev.get("receipt"):
                        httpx.post(
                            f"{API}/v1/ultron/events/received",
                            json={"receipt": ev["receipt"]},
                            trust_env=False,
                            follow_redirects=False,
                            timeout=5,
                        ).raise_for_status()
            except Exception:
                pass
            time.sleep(4)

    def interrupt(self) -> threading.Thread:
        """Retire the tray turn and any approval before listening elsewhere."""
        self.conversing = False
        self.mouth.stop()
        return self.brain.cancel()

    def set_listening(self, enabled: bool) -> None:
        self.s["listening"] = enabled
        self.ears.restart.set()
        if not enabled:
            self.interrupt()
        if self.icon is not None:
            self.icon.update_menu()

    def _set_mic(self, name: str):
        def fn(_icon, _item):
            if self.s["listening"] and self.s["mic"] != name:
                self.set_listening(False)
            self.s["mic"] = name
            save_settings(self.s)
            self.ears.restart.set()

        return fn

    def menu(self):
        import pystray
        from pystray import MenuItem as Item

        def mics():
            return [
                Item(
                    name or "Windows default input",
                    self._set_mic(name),
                    checked=lambda _i, n=name: self.s["mic"] == n,
                    radio=True,
                )
                for name in ["", *list_mics()]
            ]

        return pystray.Menu(
            Item("Open KIM", lambda *_: open_hud(), default=True),
            Item(
                "Floating widget",
                lambda *_: self.toggle_widget(),
                checked=lambda _i: self.s.get("widget", True),
            ),
            Item(
                'Listen for "Hey Kim" this session',
                lambda *_: self.set_listening(not self.s["listening"]),
                checked=lambda _i: self.s["listening"],
                enabled=lambda _i: self.services_ready,
            ),
            Item("Microphone", pystray.Menu(mics)),
            Item(
                "Start with Windows",
                lambda *_: set_autostart(not autostart_on()),
                checked=lambda _i: autostart_on(),
            ),
            pystray.Menu.SEPARATOR,
            Item("Quit Ultron", self.quit),
        )

    def toggle_widget(self) -> None:
        self.s["widget"] = not self.s.get("widget", True)
        save_settings(self.s)

    def quit(self, icon, _item) -> None:
        self.done = True
        self.ears.restart.set()
        self.interrupt().join(timeout=3)
        stop_services()
        icon.stop()

    def _boot(self) -> None:
        self.set_state("starting")
        try:
            ensure_services()
        except OSError as exc:
            log.error("Local voice startup failed: %s", type(exc).__name__)
            self.s["listening"] = False
            self.set_state("error")
            if self.icon is not None and not self.done:
                self.icon.notify(
                    "Use the running KIM desktop for voice."
                    if isinstance(exc, DesktopVoiceActive)
                    else "Check local service ports and desktop.log, then restart KIM.",
                    "KIM voice service unavailable",
                )
            return
        if self.done:
            return
        self.services_ready = True
        if self.icon is not None:
            self.icon.update_menu()
        # Online as soon as the brain answers; the voice models keep loading in the background.
        self.set_state("idle")
        threading.Thread(target=self._events, daemon=True, name="ultron-events").start()
        threading.Thread(target=self.ears.run, daemon=True, name="ultron-ears").start()
        self.mouth.say("Ultron online.")

    def run(self) -> None:
        import pystray

        self.icon = pystray.Icon(
            "ultron",
            self._image(self.COLORS["starting"]),
            "Ultron: starting up",
            self.menu(),
        )
        threading.Thread(target=self._boot, daemon=True, name="ultron-boot").start()
        self.icon.run_detached()  # tray runs in the background; the widget needs the main thread
        Widget(self).run()


def watchdog() -> None:
    """Run the app in a child process and start it again if it crashes.

    The audio and tray libraries are native code; a crash there (Windows heap corruption)
    can't be caught in Python. Quit from the tray exits with 0 and ends this too.
    """
    args = [a for a in sys.argv[1:] if a != "--child"]
    crashes: list[float] = []
    while True:
        rc = subprocess.call(
            [sys.executable, "-m", "ultron.ultron_desktop", "--child", *args]
        )
        if rc == 0:
            return
        now = time.time()
        crashes = [t for t in crashes if now - t < 300] + [now]
        log.error("Ultron desktop exited with code %#x; restarting", rc & 0xFFFFFFFF)
        if len(crashes) > 5:  # crashing over and over: stop instead of looping forever
            log.error("Ultron desktop keeps crashing; giving up")
            return
        args = [a for a in args if a != "--open"]  # the window is already open
        time.sleep(3)


def main() -> None:
    HOME_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=HOME_DIR / "desktop.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # no line per 4-second poll
    if "--child" not in sys.argv:
        watchdog()
        return
    # One copy only (a second one would answer every question twice).
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\UltronDesktop")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        if "--open" in sys.argv:  # already running: the shortcut just opens the window
            open_hud()
            time.sleep(3)
        return
    try:  # draw the orb at real pixels (sharp) instead of letting Windows stretch it
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    load_env()
    if "--open" in sys.argv:
        open_hud()
    try:
        UltronApp().run()
    except Exception:
        log.exception("Ultron desktop crashed")
        raise


if __name__ == "__main__":
    if "--check" in sys.argv:  # quick self-check, no mic or tray
        assert (
            _WAKE_PREFIX.sub("", "Hey Ultron, what's the time?").strip()
            == "what's the time?"
        )
        assert (
            _WAKE_PREFIX.match(" He Ultron")
            and _WAKE_PREFIX.match("Altron.")
            and not _WAKE_PREFIX.match("Ultraviolet light")
        )
        assert _HALLUCINATION.match("Thank you.") and not _HALLUCINATION.match(
            "thank you for the help"
        )
        assert _STOP.match("stop") and not _STOP.match("stop the music")
        print("mic:", pick_mic(""), list_mics())
        print("desktop checks ok")
    else:
        main()
