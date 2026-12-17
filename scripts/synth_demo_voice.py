"""Synthesise the demo narration with the built-in Windows voice (System.Speech).

Writes one WAV per segment under media/_audio/ plus segments.json with durations so
record_demo.py can pace the screen actions against the narration.
"""

from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from demo_segments import SEGMENTS  # noqa: E402

AUDIO = ROOT / "media" / "_audio"
VOICE = "Microsoft Zira Desktop"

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


def main() -> int:
    AUDIO.mkdir(parents=True, exist_ok=True)
    ps_file = AUDIO / "speak.ps1"
    ps_file.write_text(PS, encoding="utf-8")
    meta = []
    total = 0.0
    for seg in SEGMENTS:
        wav = AUDIO / f"{seg['id']}.wav"
        txt = AUDIO / f"{seg['id']}.txt"
        txt.write_text(seg["text"], encoding="utf-8")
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
            str(wav),
            "-Voice",
            VOICE,
            "-Rate",
            "1",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not wav.exists():
            print("TTS failed for", seg["id"], r.stderr[:400])
            return 1
        d = wav_duration(wav)
        total += d
        meta.append(
            {
                "id": seg["id"],
                "text": seg["text"],
                "wav": str(wav),
                "duration": round(d, 3),
            }
        )
        print(f"{seg['id']:14s} {d:6.2f}s")
    (AUDIO / "segments.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"total narration {total:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
