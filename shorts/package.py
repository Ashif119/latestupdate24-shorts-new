"""Turns (article, script) into the full review package:
short.mp4, voiceover.mp3, subtitles.srt, draft_script.json, youtube_metadata.json, scene images."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import footage, tts
from .articles import Article
from .config import BRAND_NAME, SITE_URL, YT_CATEGORY_ID
from .render import (Ctx, captions, mix_audio, plan, preview_frames, render_scenes)


def _ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _hashtag(tag: str) -> str:
    t = re.sub(r"[^0-9A-Za-z]+", "", tag.title())
    return f"#{t}" if t else ""


def youtube_metadata(article: Article, script: dict, warnings: list[str], credits: list[str] | None = None) -> dict:
    official = script.get("official_source", "")
    if official not in article.links:  # only trust links that really are in the article
        official = ""
    tags_in = [str(t) for t in script.get("tags", [])][:15]
    tags, size = [], 0
    for t in ["Latest Update 24", *tags_in, "YouTube Shorts"]:
        if size + len(t) + 1 > 450:
            break
        tags.append(t)
        size += len(t) + 1
    hashtags = ["#Shorts", "#LatestUpdate24"] + [h for h in (_hashtag(t) for t in tags_in[:2]) if h]
    desc = [str(script.get("description", "")).strip(), "",
            f"Poora article: {article.link or SITE_URL}"]
    if official:
        desc.append(f"Official source: {official}")
    if credits:
        desc += ["", "Stock footage:", *credits]
    desc += ["", "Yeh video article ki jaankari par based hai. Koi bhi faisla lene se pehle official source par details zaroor verify karein.",
             "Voiceover: AI-generated.", "", " ".join(dict.fromkeys(hashtags))]
    return {
        "article_id": article.id,
        "title": str(script["title"]).strip()[:95],
        "description": "\n".join(desc)[:4900],
        "tags": tags,
        "hashtags": list(dict.fromkeys(hashtags)),
        "category_id": YT_CATEGORY_ID,
        "source_url": official,
        "blog_url": article.link or SITE_URL,
        "fact_check_warnings": warnings,
        "requires_human_review": True,
        "upload_status": "NOT_UPLOADED",
    }


def build(article: Article, script: dict, out_dir: Path, warnings: list[str], engine: str = "auto") -> dict:
    out_dir = Path(out_dir)
    work = out_dir / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    scenes = script["scenes"]

    # 1. voice (one wav per scene -> durations drive the video timing)
    wavs, speech, used = [], [], set()
    for i, sc in enumerate(scenes, 1):
        w = work / f"seg{i}.wav"
        used.add(tts.synth(sc["narration_tts"], w, engine))
        wavs.append(w)
        speech.append(tts.duration(w))
        print(f"[tts] scene {i}: {speech[-1]:.1f}s")
    pl, total = plan(scenes, speech)
    caps = captions(scenes, pl)

    # 2. picture
    ctx = Ctx(article.id, article.image)
    bgs, credits = footage.prepare(scenes, [p["dur"] for p in pl], article.links + [article.link], work)
    silent = render_scenes(ctx, scenes, pl, caps, work, bgs)
    preview_frames(ctx, scenes, pl, caps, out_dir / "assets" / "scenes", bgs)

    # 3. sound: mix -> normalise -> mp3 (reference format: 24 kHz mono 48k) -> mux
    raw = work / "voice_raw.wav"
    mix_audio(pl, wavs, total, raw)
    mp3 = out_dir / "voiceover.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af",
                    "highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=24000", "-ac", "1",
                    "-c:a", "libmp3lame", "-b:a", "48k", str(mp3)], check=True)
    final = out_dir / "short.mp4"
    tmp = out_dir / "short.tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(mp3), "-map", "0:v",
                    "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
                    "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(final)

    # 4. text files
    srt = "\n".join(f"{i}\n{_ts(a)} --> {_ts(b)}\n{c}\n" for i, (a, b, c) in enumerate(caps, 1))
    (out_dir / "subtitles.srt").write_text(srt, encoding="utf-8")
    meta = youtube_metadata(article, script, warnings, credits)
    (out_dir / "youtube_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    draft = {
        "article_id": article.id, "article_title": article.title, "article_link": article.link,
        "title": script["title"], "narration": " ".join(s["narration_hinglish"] for s in scenes),
        "scenes": scenes, "tts_engine": sorted(used), "duration_seconds": round(total, 1),
        "fact_check_warnings": warnings, "requires_human_review": True,
    }
    (out_dir / "draft_script.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"[package] done: {final} ({total:.1f}s, voice={sorted(used)})")
    return {"video": str(final), "duration": total, "warnings": warnings, "meta": meta}
