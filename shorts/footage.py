"""Real footage for 'clip' scenes: (1) free stock clips from the Pexels API, (2) a recording of a real
public web page (Playwright). Everything ends up as one 1080x1920 background mp4 per scene, with a cut
(alternating punch-in) every CUT_EVERY seconds. If nothing can be fetched the caller falls back to graphics."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import CACHE_DIR, CUT_EVERY, FPS, H, PEXELS_API_KEY, SCREEN_RECORD, W

UA = {"User-Agent": "latestupdate24-shorts/1.0 (+https://latestupdate24.com)"}
CACHE = CACHE_DIR.parent / "shorts-footage"


def _ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def probe_duration(p: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True, check=True).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


# ------------------------------------------------------------------ stock (Pexels)
def _pick_file(video: dict) -> dict | None:
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("link")]
    if not files:
        return None
    portrait = [f for f in files if (f.get("height") or 0) >= (f.get("width") or 0)]
    pool = portrait or files
    return min(pool, key=lambda f: abs((f.get("width") or 0) - 1080))


def search_stock(query: str, n: int = 2) -> list[dict]:
    """[{path, credit}] for up to n different clips. Empty list when no key / nothing found."""
    if not PEXELS_API_KEY:
        print("[footage] PEXELS_API_KEY not set -> no stock clips")
        return []
    q = re.sub(r"\s+", " ", query).strip()
    try:
        r = requests.get("https://api.pexels.com/videos/search", headers={**UA, "Authorization": PEXELS_API_KEY},
                         params={"query": q, "orientation": "portrait", "size": "medium", "per_page": 12}, timeout=30)
    except Exception as e:
        print(f"[footage] Pexels request failed: {e}")
        return []
    if r.status_code != 200:
        print(f"[footage] Pexels HTTP {r.status_code}: {r.text[:150]}")
        return []
    out: list[dict] = []
    for v in r.json().get("videos", []):
        if len(out) >= n:
            break
        if (v.get("duration") or 0) < 4:
            continue
        f = _pick_file(v)
        if not f:
            continue
        CACHE.mkdir(parents=True, exist_ok=True)
        path = CACHE / f"pexels_{v['id']}.mp4"
        if not path.exists():
            try:
                d = requests.get(f["link"], headers=UA, timeout=120)
                d.raise_for_status()
                path.write_bytes(d.content)
            except Exception as e:
                print(f"[footage] download failed for pexels {v['id']}: {e}")
                continue
        user = v.get("user", {})
        out.append({"path": path, "credit": f"Video by {user.get('name', 'a Pexels contributor')} on Pexels ({v.get('url', 'https://www.pexels.com')})"})
    print(f"[footage] stock '{q}': {len(out)} clip(s)")
    return out


# ------------------------------------------------------------------ screen recording (Playwright)
def screen_url_ok(url: str, allowed: list[str]) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and bool(u.netloc) and url in allowed


def record_screen(url: str, seconds: float, out_mp4: Path, allow_file: bool = False) -> Path | None:
    """Scrolls a public page slowly and records it as a phone-sized video. No logins, no form input."""
    if not SCREEN_RECORD:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("[footage] playwright not installed -> no screen recording")
        return None
    tmpdir = out_mp4.parent / (out_mp4.stem + "_pw")
    tmpdir.mkdir(parents=True, exist_ok=True)
    seconds = max(4.0, seconds)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 540, "height": 960}, device_scale_factor=1, is_mobile=True,
                                      has_touch=True, locale="en-IN", record_video_dir=str(tmpdir),
                                      record_video_size={"width": W // 2, "height": H // 2})
            page = ctx.new_page()
            t0 = time.time()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            skip = max(0.0, time.time() - t0 - 0.3)  # drop the blank "page is loading" frames at the start
            page.wait_for_timeout(1500)
            total_h = page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
            travel = max(0, min(total_h - 960, 2400))
            steps = int(seconds * 10)
            for i in range(steps):
                page.evaluate(f"window.scrollTo(0, {travel * (i / max(1, steps - 1)):.0f})")
                page.wait_for_timeout(100)
            vid = page.video
            ctx.close()
            webm = Path(vid.path())
            browser.close()
        _ff("-ss", f"{skip:.2f}", "-i", str(webm), "-vf", f"scale={W}:{H}:flags=bicubic,fps={FPS}", "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", str(out_mp4))
        print(f"[footage] recorded {url} ({seconds:.0f}s)")
        return out_mp4
    except Exception as e:
        print(f"[footage] screen recording failed for {url}: {e}")
        return None


# ------------------------------------------------------------------ background builder
def build_background(clips: list[Path], dur: float, out: Path, punch: bool = True, hold_last: bool = False) -> Path:
    """One 1080x1920 mp4 of exactly `dur` seconds. Cuts every CUT_EVERY s, alternating clips and a 1.0x / 1.12x punch-in."""
    out.parent.mkdir(parents=True, exist_ok=True)
    nseg = max(1, round(dur / CUT_EVERY)) if punch else 1
    seg = dur / nseg
    parts, cursors = [], [0.0] * len(clips)
    for i in range(nseg):
        k = i % len(clips)
        src = clips[k]
        cd = probe_duration(src) or seg
        off = cursors[k] % max(0.1, cd - seg) if cd > seg + 0.2 else 0.0
        cursors[k] += seg
        z = 1.12 if (punch and i % 2 == 1) else 1.0
        vf = (f"scale={math.ceil(W * z)}:{math.ceil(H * z)}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},fps={FPS},setsar=1")
        if hold_last:
            vf += f",tpad=stop_mode=clone:stop_duration={seg:.2f}"
        p = out.with_name(f"{out.stem}_seg{i}.mp4")
        _ff("-stream_loop", "-1", "-ss", f"{off:.2f}", "-i", str(src), "-t", f"{seg:.3f}", "-vf", vf, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(p))
        parts.append(p)
    lst = out.with_name(out.stem + "_list.txt")
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    _ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out))
    for p in parts:
        p.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    return out


def prepare(scenes: list[dict], durations: list[float], article_links: list[str], work: Path) -> tuple[dict[int, Path], list[str]]:
    """Returns ({scene_index: background mp4}, [attribution lines]). Scenes that fail are simply missing (graphic fallback)."""
    from .config import FOOTAGE
    bgs: dict[int, Path] = {}
    credits: list[str] = []
    if not FOOTAGE:
        return bgs, credits
    for i, (sc, dur) in enumerate(zip(scenes, durations)):
        if sc.get("template") != "clip":
            continue
        out = work / f"bg{i + 1}.mp4"
        try:
            if sc.get("visual") == "screen" and sc.get("screen_url") and screen_url_ok(sc["screen_url"], article_links):
                rec = record_screen(sc["screen_url"], dur, work / f"screen{i + 1}.mp4")
                if rec:
                    bgs[i] = build_background([rec], dur, out, punch=False, hold_last=True)
                    continue
            if sc.get("stock_query"):
                found = search_stock(sc["stock_query"], n=2)
                if found:
                    bgs[i] = build_background([f["path"] for f in found], dur, out)
                    credits += [f["credit"] for f in found]
        except Exception as e:
            print(f"[footage] scene {i + 1}: footage failed ({e}); using graphic fallback")
    return bgs, list(dict.fromkeys(credits))
