"""Command line entry point used by the GitHub Actions workflow (and by you locally).

  python -m shorts.cli build   [--article-json F --image I | --post-id N] [--script-json F]
  python -m shorts.cli notify  --dir out/<id>            (Telegram review message)
  python -m shorts.cli upload  --dir out/<id> [--privacy private|unlisted|public]
  python -m shorts.cli message --text "..."
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from . import articles, notify, state
from .config import ROOT, TTS_ENGINE, YT_PRIVACY


def gh_output(**kw) -> None:
    path = os.getenv("GITHUB_OUTPUT")
    line = "".join(f"{k}={v}\n" for k, v in kw.items())
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    print("[output]", kw)


def cmd_build(a) -> int:
    done = set() if a.force else state.done_ids()
    if a.article_json:
        art = articles.load_json_article(a.article_json, a.image, a.link, a.id)
        if art.id in done:
            print(f"[build] {art.id} already processed, nothing to do")
            gh_output(built="false")
            return 0
    else:
        art = articles.fetch_wp_latest(done, Path(a.out) / "_img", a.post_id or "")
        if art is None:
            print("[build] no new article to process")
            gh_output(built="false")
            return 0
    print(f"[build] article: {art.title!r} (id={art.id})")
    from . import policy
    hit = policy.graphic_only_reason(art)
    if hit and art.image:
        print(f"[build] topic keyword {hit!r}: article image is NOT used (graphics-only video, copyright safety)")
        art.image = None

    from . import package, scriptgen
    if a.script_json:
        script, warnings = scriptgen.load_script(a.script_json, art.text, art.links)
    else:
        script, warnings = scriptgen.generate(art)
    if warnings:
        print("[build] fact-check warnings:", *warnings, sep="\n  - ")

    out_dir = Path(a.out) / art.id
    res = package.build(art, script, out_dir, warnings, a.tts)
    if not a.no_state:
        state.mark(art.id, "built", title=art.title, link=art.link)
    gh_output(built="true", dir=str(out_dir), id=art.id, title=art.title.replace("\n", " "),
              warnings=len(warnings))
    return 0


def _caption(meta: dict) -> str:
    lines = [f"🎬 {meta['title']}", ""]
    w = meta.get("fact_check_warnings") or []
    lines.append("⚠️ Fact-check warnings:\n- " + "\n- ".join(w) if w else "✅ Fact-check: sab numbers article mein mile.")
    run = notify.run_url()
    lines += ["", "Approve karne ke liye GitHub Actions run kholein (upload job 'Review and approve' dabayein):"]
    lines.append(run or "(local run)")
    return "\n".join(lines)


def cmd_notify(a) -> int:
    d = Path(a.dir)
    meta = json.loads((d / "youtube_metadata.json").read_text(encoding="utf-8"))
    notify.video(d / "short.mp4", _caption(meta))
    return 0


def cmd_message(a) -> int:
    notify.message(a.text)
    return 0


def cmd_upload(a) -> int:
    from . import youtube

    d = Path(a.dir)
    meta = json.loads((d / "youtube_metadata.json").read_text(encoding="utf-8"))
    try:
        vid = youtube.upload(d / "short.mp4", meta, a.privacy)
    except Exception as e:
        if "invalid_grant" in str(e):
            msg = ("❌ YouTube token expire/revoke ho gaya (invalid_grant). Video build ho chuki hai aur 14 din tak "
                   "Actions artifact me rakhi hai. Fix: Google Cloud -> OAuth consent screen/Audience me app ko "
                   "'In production' karo, phir tools/youtube_auth.py se naya YT_REFRESH_TOKEN banakar GitHub secret "
                   "badlo, aur is run par 'Re-run failed jobs' dabao.\n"
                   f"{os.getenv('GITHUB_SERVER_URL', '')}/{os.getenv('GITHUB_REPOSITORY', '')}/actions/runs/{os.getenv('GITHUB_RUN_ID', '')}")
            print(msg)
            try:
                notify.message(msg)
            except Exception:
                pass
            return 1
        raise
    url = f"https://youtube.com/shorts/{vid}"
    meta.update(upload_status="UPLOADED", video_id=vid, youtube_url=url, privacy=a.privacy)
    (d / "youtube_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.no_state:
        state.mark(meta["article_id"], "uploaded", video_id=vid, youtube_url=url)
    notify.message(f"✅ Upload ho gaya ({a.privacy}): {meta['title']}\n{url}")
    gh_output(video_id=vid, url=url)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="shorts")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build")
    b.add_argument("--article-json"); b.add_argument("--image"); b.add_argument("--link", default="")
    b.add_argument("--id", default=""); b.add_argument("--post-id", default="")
    b.add_argument("--script-json", help="skip Claude and use this script (testing / manual edits)")
    b.add_argument("--tts", default=TTS_ENGINE, choices=["auto", "edge", "piper"])
    b.add_argument("--out", default=str(ROOT / "out"))
    b.add_argument("--force", action="store_true", help="ignore the processed-articles ledger")
    b.add_argument("--no-state", action="store_true")
    b.set_defaults(fn=cmd_build)

    n = sub.add_parser("notify"); n.add_argument("--dir", required=True); n.set_defaults(fn=cmd_notify)
    m = sub.add_parser("message"); m.add_argument("--text", required=True); m.set_defaults(fn=cmd_message)
    u = sub.add_parser("upload")
    u.add_argument("--dir", required=True)
    u.add_argument("--privacy", default=YT_PRIVACY, choices=["private", "unlisted", "public"])
    u.add_argument("--no-state", action="store_true")
    u.set_defaults(fn=cmd_upload)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
