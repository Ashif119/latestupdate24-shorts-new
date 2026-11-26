"""Text-to-speech. Edge TTS (natural Hindi neural voice, free, needs internet access to
Microsoft's endpoint - works on GitHub runners) with an offline Piper fallback."""
from __future__ import annotations

import asyncio
import subprocess
import tarfile
import wave
from pathlib import Path

import requests

from .config import (CACHE_DIR, EDGE_RATE, EDGE_VOICE, PIPER_LENGTH_SCALE, PIPER_VOICE, TTS_ENGINE)

TRIM = ("silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB,areverse")


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def _edge(text: str, out_wav: Path) -> None:
    import edge_tts

    mp3 = out_wav.with_suffix(".edge.mp3")

    async def run():
        await edge_tts.Communicate(text, EDGE_VOICE, rate=EDGE_RATE).save(str(mp3))

    last = None
    for _ in range(3):
        try:
            asyncio.run(asyncio.wait_for(run(), timeout=90))
            if mp3.exists() and mp3.stat().st_size > 2000:
                break
        except Exception as e:  # network hiccup: retry
            last = e
    else:
        raise RuntimeError(f"edge-tts failed: {last}")
    _ffmpeg("-i", str(mp3), "-af", TRIM, "-ar", "22050", "-ac", "1", str(out_wav))
    mp3.unlink(missing_ok=True)


_piper_voice = None


def _piper_model() -> tuple[Path, Path]:
    d = CACHE_DIR / f"piper-hi_IN-{PIPER_VOICE}-medium"
    onnx, cfg = d / f"hi_IN-{PIPER_VOICE}-medium.onnx", d / f"hi_IN-{PIPER_VOICE}-medium.onnx.json"
    if onnx.exists() and cfg.exists():
        return onnx, cfg
    d.mkdir(parents=True, exist_ok=True)
    name = f"vits-piper-hi_IN-{PIPER_VOICE}-medium"
    url = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{name}.tar.bz2"
    arch = d / "model.tar.bz2"
    with requests.get(url, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(arch, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    with tarfile.open(arch, "r:bz2") as t:
        for m in t.getmembers():
            base = Path(m.name).name
            if base in (onnx.name, cfg.name):
                m.name = base
                t.extract(m, d)  # only the two files we need, no path tricks
    arch.unlink(missing_ok=True)
    return onnx, cfg


def _piper(text: str, out_wav: Path) -> None:
    global _piper_voice
    from piper import PiperVoice, SynthesisConfig

    if _piper_voice is None:
        onnx, cfg = _piper_model()
        _piper_voice = PiperVoice.load(str(onnx), config_path=str(cfg))
    raw = out_wav.with_suffix(".raw.wav")
    with wave.open(str(raw), "wb") as w:
        _piper_voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=PIPER_LENGTH_SCALE))
    _ffmpeg("-i", str(raw), "-af", TRIM, "-ar", "22050", "-ac", "1", str(out_wav))
    raw.unlink(missing_ok=True)


def synth(text: str, out_wav: Path, engine: str = TTS_ENGINE) -> str:
    """Writes a 22.05 kHz mono wav, returns the engine that produced it."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if engine in ("auto", "edge"):
        try:
            _edge(text, out_wav)
            return "edge"
        except Exception as e:
            if engine == "edge":
                raise
            print(f"[tts] edge failed ({e}); falling back to piper")
    _piper(text, out_wav)
    return "piper"


def duration(wav: Path) -> float:
    with wave.open(str(wav)) as r:
        return r.getnframes() / r.getframerate()
