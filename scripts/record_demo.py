"""Record the PawPulse product demo (screen capture + synthesised voice-over) -> media/demo-pawpulse.mp4.

Prerequisites:
  * PawPulse running on http://localhost:8000 with a FRESH database (restart after deleting data/pawpulse.db*).
  * Narration already synthesised:  python scripts/synth_demo_voice.py
  * `playwright` (pip, dev-only) + local Chrome + `ffmpeg` on PATH.

The script drives the real app with Playwright, captures a 1280x720 video, mixes the
per-segment narration WAVs at the recorded segment timestamps, and encodes H.264/AAC MP4.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "media" / "_audio"
OUT = ROOT / "media" / "demo-pawpulse.mp4"
BASE = "http://localhost:8000"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
VIEW = {"width": 1280, "height": 720}
GAP = 0.28


def pause(page, ms: int) -> None:
    page.wait_for_timeout(ms)


# --------------------------------------------------------------------------- actions


def act_01_welcome(page):
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector("#mission-grid .mission-card", timeout=25000)
    page.wait_for_function(
        "document.querySelectorAll('#digest-grid .digest-card').length === 3",
        timeout=25000,
    )
    pause(page, 1100)


def act_02_digest(page):
    page.evaluate(
        "document.querySelector('#digest-title').scrollIntoView({block:'start'})"
    )
    pause(page, 700)
    page.locator("#digest-grid .digest-card").first.hover()
    pause(page, 900)
    page.locator("#digest-grid .digest-card").nth(1).hover()
    pause(page, 600)


def act_03_feed(page):
    page.evaluate(
        "document.querySelector('#feed-title').scrollIntoView({block:'start'})"
    )
    pause(page, 600)
    page.click('.chip-filter[data-species="2"]')
    pause(page, 1000)
    page.click('.chip-filter[data-species=""]')
    pause(page, 600)
    page.fill("#feed-search", "Kopi")
    pause(page, 1200)
    page.fill("#feed-search", "")
    pause(page, 700)
    page.click('.seg[data-status="funded"]')
    pause(page, 1100)
    page.click('.seg[data-status="open"]')
    pause(page, 800)
    page.evaluate(
        "document.querySelector('#feed-title').scrollIntoView({block:'start'})"
    )
    pause(page, 400)


def act_04_donate(page):
    page.locator('#mission-grid button[data-action="detail"]').first.click()
    pause(page, 2200)
    page.keyboard.press("Escape")
    pause(page, 500)
    page.locator('#mission-grid button[data-action="donate"]').first.click()
    page.wait_for_selector("#dn-name", timeout=10000)
    pause(page, 500)
    page.fill("#dn-name", "Aisyah Rahman")
    pause(page, 300)
    page.locator('#dn-amounts button[data-amt="50"]').click()
    pause(page, 1300)
    page.click("#dn-submit")
    page.wait_for_selector("#donate-content [data-dn-close]", timeout=15000)
    pause(page, 1900)


def act_05_studio(page):
    page.locator("#donate-content [data-dn-close]").click()
    pause(page, 400)
    page.click('button[data-tab="studio"]')
    pause(page, 800)
    page.click('button[data-preset="legit"]')
    pause(page, 700)
    page.click("#btn-analyze")
    page.wait_for_function(
        "document.querySelector('#studio-curve').innerHTML.length > 200", timeout=25000
    )
    pause(page, 700)
    page.evaluate("window.scrollTo(0,0)")
    pause(page, 500)
    page.evaluate(
        "document.querySelector('#studio-summary').scrollIntoView({block:'center'})"
    )
    pause(page, 3200)
    page.evaluate(
        "document.querySelector('#studio-curve').scrollIntoView({block:'center'})"
    )
    pause(page, 4200)
    page.evaluate(
        "document.querySelector('#studio-fraud').scrollIntoView({block:'center'})"
    )
    pause(page, 2200)
    page.evaluate(
        "document.querySelector('#studio-suggestions').scrollIntoView({block:'center'})"
    )
    pause(page, 2800)
    page.evaluate(
        "document.querySelector('#btn-publish').scrollIntoView({block:'center'})"
    )
    pause(page, 2500)


def act_06_publish(page):
    page.click("#btn-publish")
    page.wait_for_selector("#studio-publish-result", timeout=15000)
    pause(page, 900)
    page.evaluate(
        "document.querySelector('#studio-publish-result').scrollIntoView({block:'center'})"
    )
    pause(page, 3200)


def act_07_redflag(page):
    page.evaluate("window.scrollTo(0,0)")
    pause(page, 400)
    page.click('button[data-preset="redflag"]')
    pause(page, 500)
    page.click("#btn-analyze")
    page.wait_for_function(
        "document.querySelector('#studio-fraud').innerText.includes('BLOCK')",
        timeout=25000,
    )
    pause(page, 500)
    page.evaluate(
        "document.querySelector('#studio-summary').scrollIntoView({block:'center'})"
    )
    pause(page, 2200)
    page.evaluate(
        "document.querySelector('#studio-fraud').scrollIntoView({block:'center'})"
    )
    pause(page, 3400)
    page.click("#btn-publish")
    page.wait_for_selector("#studio-publish-result", timeout=15000)
    pause(page, 700)
    page.evaluate(
        "document.querySelector('#studio-publish-result').scrollIntoView({block:'center'})"
    )
    pause(page, 2800)


def act_08_community(page):
    page.click('button[data-tab="community"]')
    page.wait_for_selector(
        'form.challenge-form[data-challenge="CH-STORY"]', timeout=15000
    )
    pause(page, 600)
    form = page.locator('form.challenge-form[data-challenge="CH-STORY"]')
    form.locator('input[name="actor_name"]').fill("Aisyah Rahman")
    story = (
        "Milo arrived at our porch during a thunderstorm, shivering under a plastic chair and too frightened to eat. "
        "Over three weeks of patience, hand-feeding and gentle play he learned to trust again. Today he greets every "
        "visitor at the gate and naps beside our resident senior cat, and his vaccination course is nearly complete."
    )
    form.locator('textarea[name="content"]').fill(story)
    pause(page, 2200)
    form.locator('button[type="submit"]').click()
    pause(page, 2400)
    page.evaluate("window.scrollTo(0,0)")
    pause(page, 1400)


def act_09_furkeep(page):
    page.click('button[data-tab="furkeep"]')
    page.wait_for_selector("#premium-form", timeout=15000)
    pause(page, 600)
    page.fill("#fu-name", "Nadia Rahman")
    page.fill("#fu-email", "nadia@example.my")
    page.fill("#fu-pet", "Coco")
    pause(page, 500)
    page.click("#btn-subscribe")
    page.wait_for_function(
        "document.querySelector('#premium-result') && document.querySelector('#premium-result').innerText.length > 30",
        timeout=15000,
    )
    pause(page, 1100)
    page.evaluate(
        "document.querySelector('#premium-result').scrollIntoView({block:'center'})"
    )
    pause(page, 4200)


def act_10a_hold(page):
    page.click('button[data-tab="discover"]')
    pause(page, 700)
    page.evaluate(
        "document.querySelector('#feed-title').scrollIntoView({block:'start'})"
    )
    pause(page, 600)
    page.locator('#mission-grid button[data-action="donate"]').first.click()
    page.wait_for_selector("#dn-amount", timeout=10000)
    pause(page, 500)
    page.fill("#dn-amount", "1500")
    page.fill("#dn-name", "Farid H.")
    pause(page, 700)
    page.click("#dn-submit")
    page.wait_for_selector("#donate-content [data-dn-close]", timeout=15000)
    pause(page, 3400)


def act_10b_ops(page):
    page.locator("#donate-content [data-dn-close]").click()
    pause(page, 400)
    page.click('button[data-tab="ops"]')
    page.wait_for_function(
        "document.querySelector('#econ-results') && document.querySelector('#econ-results').innerText.includes('6,071')",
        timeout=60000,
    )
    pause(page, 900)
    page.evaluate("window.scrollTo(0,0)")
    pause(page, 1200)
    page.evaluate(
        "document.querySelector('#ops-flagged-donations').scrollIntoView({block:'center'})"
    )
    pause(page, 1000)
    page.locator(
        '#ops-flagged-donations button[data-don][data-decision="approve"]'
    ).first.click()
    pause(page, 1800)
    page.evaluate(
        "document.querySelector('#ops-applications').scrollIntoView({block:'center'})"
    )
    pause(page, 2200)


def act_11_economics(page):
    page.evaluate(
        "document.querySelector('#econ-results').scrollIntoView({block:'start'})"
    )
    pause(page, 3600)
    page.evaluate("window.scrollBy(0, 520)")
    pause(page, 4200)
    page.evaluate(
        "document.querySelector('#econ-results').scrollIntoView({block:'end'})"
    )
    pause(page, 3800)


def act_12_outro(page):
    page.evaluate(
        "document.querySelector('#econ-results').scrollIntoView({block:'start'})"
    )
    pause(page, 400)


ACTIONS = {
    "01_welcome": act_01_welcome,
    "02_digest": act_02_digest,
    "03_feed": act_03_feed,
    "04_donate": act_04_donate,
    "05_studio": act_05_studio,
    "06_publish": act_06_publish,
    "07_redflag": act_07_redflag,
    "08_community": act_08_community,
    "09_furkeep": act_09_furkeep,
    "10a_hold": act_10a_hold,
    "10b_ops": act_10b_ops,
    "11_economics": act_11_economics,
    "12_outro": act_12_outro,
}


# --------------------------------------------------------------------------- audio / video


def build_narration(meta, offsets, total: float) -> tuple[Path, float]:
    with wave.open(meta[0]["wav"], "rb") as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
    if ch != 1 or sw != 2:
        raise RuntimeError(f"unexpected narration format: ch={ch} sw={sw}")
    buf = bytearray(int(total * sr) * 2)
    for seg, off in zip(meta, offsets):
        with wave.open(seg["wav"], "rb") as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (sr, ch, sw):
                raise RuntimeError("narration WAV formats differ")
            frames = w.readframes(w.getnframes())
        start = int(off * sr) * 2
        if start >= len(buf):
            continue
        end = min(len(buf), start + len(frames))
        buf[start:end] = frames[: end - start]
        if end < start + len(frames):
            print(f"warning: narration for {seg['id']} truncated at end of track")
    out = AUDIO / "narration.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(sw)
        w.setframerate(sr)
        w.writeframes(bytes(buf))
    return out, len(buf) / 2 / sr


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(r.stdout.strip())


def main() -> int:
    meta = json.loads((AUDIO / "segments.json").read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp(prefix="pawpulse-rec-"))
    offsets: list[float] = []
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(CHROME), headless=True)
        t0 = time.perf_counter()
        ctx = browser.new_context(
            viewport=VIEW,
            device_scale_factor=1,
            record_video_dir=str(tmp),
            record_video_size=VIEW,
        )
        page = ctx.new_page()
        page.on(
            "console", lambda m: errors.append(m.text) if m.type == "error" else None
        )
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            for seg in meta:
                offsets.append(time.perf_counter() - t0)
                print(
                    f"[{time.perf_counter() - t0:7.2f}s] {seg['id']} ({seg['duration']:.2f}s audio)",
                    flush=True,
                )
                ACTIONS[seg["id"]](page)
                target = (
                    seg["duration"] + GAP + (1.6 if seg["id"] == "12_outro" else 0.0)
                )
                while time.perf_counter() - t0 - offsets[-1] < target:
                    pause(page, 60)
        except Exception as exc:  # noqa: BLE001
            print("recording error:", repr(exc)[:800], flush=True)
            errors.append("recording error: " + repr(exc)[:400])
        ctx.close()
        video_raw = Path(page.video.path())
        browser.close()

    if not video_raw.exists():
        print("no video produced")
        return 1
    keep = tmp / "raw.webm"
    shutil.copy2(video_raw, keep)
    video_dur = probe_duration(keep)
    last = meta[-1]
    audio_need = offsets[-1] + last["duration"] + 0.9
    total = max(video_dur, audio_need)
    narration, _ = build_narration(meta, offsets, total)
    fade_out = max(0.0, min(video_dur, total) - 0.9)
    vf = f"fps=25,format=yuv420p,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.2f}:d=0.9"
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(keep),
        "-i",
        str(narration),
        "-filter_complex",
        f"[0:v]{vf}[v]",
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-t",
        f"{min(video_dur, total):.2f}",
        "-movflags",
        "+faststart",
        str(OUT),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("ffmpeg failed:", r.stderr[-1200:])
        return 1
    (AUDIO / "offsets.json").write_text(
        json.dumps(
            {"offsets": offsets, "video_raw": str(keep), "total": total}, indent=2
        ),
        encoding="utf-8",
    )
    print("console errors:", errors[:6])
    print(
        f"raw video {video_dur:.2f}s, audio mix {total:.2f}s -> {OUT} ({OUT.stat().st_size / 1e6:.2f} MB)"
    )
    for seg, off in zip(meta, offsets):
        print(f"  {off:7.2f}s  {seg['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
