"""Synthesise the demo narration with a natural neural TTS voice.

Uses Microsoft Edge neural TTS (`edge-tts`, dev-only dependency, needs network)
with `en-US-AvaMultilingualNeural` by default. Writes one 24 kHz mono 16-bit WAV
per segment under media/_audio/ plus segments.json with durations so
record_demo.py can pace the screen actions against the narration.

Override the voice or rate with PAWPULSE_TTS_VOICE / PAWPULSE_TTS_RATE
(edge-tts prosody syntax, e.g. "+6%"). If edge-tts or the network is unavailable,
falls back to the built-in Windows System.Speech voice (Microsoft Zira Desktop).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from demo_segments import SEGMENTS  # noqa: E402

AUDIO = ROOT / "media" / "_audio"
VOICE = os.environ.get("PAWPULSE_TTS_VOICE", "en-US-AvaMultilingualNeural")
RATE = os.environ.get("PAWPULSE_TTS_RATE", "+6%")
FALLBACK_VOICE = "Microsoft Zira Desktop"

PS = r"""
param([string]$TextFile, [string]$OutFile, [string]$Voice, [int]$Rate)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
if ($voices -contains $Voice) { $s.SelectVoice($Voice) }
$s.Rate = $Rate
$text = [System.IO.File]::ReadAllText($TextFile, [System.Text.Encoding]::UTF8)
$s.SetOutputToWaveFile($OutFile)
$s.Speak($text)
$s.Dispose()
"""


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def synth_edge_tts(text: str, out_wav: Path) -> None:
    """Generate MP3 with edge-tts and transcode to mono 16-bit 24 kHz WAV."""
    import edge_tts  # type: ignore[import-not-found]

    mp3 = out_wav.with_suffix(".mp3")

    async def _save() -> None:
        communicate = edge_tts.Communicate(text, VOICE, rate=RATE)
        await communicate.save(str(mp3))

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            asyncio.run(_save())
            if not mp3.exists() or mp3.stat().st_size < 1000:
                raise RuntimeError("edge-tts returned empty audio")
            break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            print(f"  edge-tts attempt {attempt + 1} failed: {exc}")
            time.sleep(1.5 * (attempt + 1))
    else:
        raise RuntimeError(f"edge-tts failed: {last_err}")

    r = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(mp3),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if r.returncode != 0 or not out_wav.exists():
        raise RuntimeError("ffmpeg failed: " + r.stderr[-400:])
    mp3.unlink(missing_ok=True)


def synth_windows_sapi(text: str, out_wav: Path) -> None:
    ps_file = AUDIO / "speak.ps1"
    ps_file.write_text(PS, encoding="utf-8")
    txt = out_wav.with_suffix(".txt")
    txt.write_text(text, encoding="utf-8")
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(ps_file),
        "-TextFile",
        str(txt),
        "-OutFile",
        str(out_wav),
        "-Voice",
        FALLBACK_VOICE,
        "-Rate",
        "1",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not out_wav.exists():
        raise RuntimeError(f"Windows TTS failed: {r.stderr[:400]}")


def main() -> int:
    AUDIO.mkdir(parents=True, exist_ok=True)
    meta = []
    total = 0.0
    engine = "edge-tts"
    for seg in SEGMENTS:
        wav = AUDIO / f"{seg['id']}.wav"
        try:
            synth_edge_tts(seg["text"], wav)
        except Exception as exc:  # noqa: BLE001
            print(
                f"neural TTS unavailable for {seg['id']} ({exc}); using Windows SAPI fallback"
            )
            engine = "windows-sapi"
            synth_windows_sapi(seg["text"], wav)
        d = wav_duration(wav)
        total += d
        meta.append(
            {
                "id": seg["id"],
                "text": seg["text"],
                "wav": str(wav),
                "duration": round(d, 3),
                "engine": engine,
                "voice": VOICE if engine == "edge-tts" else FALLBACK_VOICE,
                "rate": RATE if engine == "edge-tts" else "+0%",
            }
        )
        print(
            f"{seg['id']:14s} {d:6.2f}s  [{engine} {VOICE if engine == 'edge-tts' else FALLBACK_VOICE}]"
        )
    (AUDIO / "segments.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"total narration {total:.2f}s ({engine})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
