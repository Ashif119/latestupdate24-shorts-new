import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
SCENES_DIR = ROOT / "assets" / "scenes"

AUDIO = OUT / "voiceover.mp3"
SRT = OUT / "subtitles.srt"
SCRIPT = OUT / "draft_script.json"
VIDEO = OUT / "latestupdate24_shorts_v11_logo.mp4"

W, H, FPS = 1080, 1920, 30
TRANSITION = 0.5


def run(cmd):
    subprocess.run(cmd, check=True, cwd=ROOT)


def get_duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())


import re

def parse_srt(path):
    content = path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\s*\r?\n", content.strip())
    entries = []

    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            continue

        start_text, end_text = [
            part.strip() for part in lines[1].split("-->")
        ]

        def seconds(value):
            hh, mm, rest = value.split(":")
            ss, ms = rest.split(",")
            return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000

        text = " ".join(lines[2:]).replace("'", r"\'").replace(":", r"\:")
        entries.append((seconds(start_text), seconds(end_text), text))

    return entries

def main():
    for path in (AUDIO, SRT, SCRIPT):
        if not path.exists():
            raise FileNotFoundError(f"Required file missing: {path}")

    data = json.loads(SCRIPT.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])

    if len(scenes) != 5:
        raise ValueError(f"Expected 5 scenes, found {len(scenes)}")

    images = [SCENES_DIR / f"scene_{i:02d}.png"
              for i in range(1, 6)]

    for image in images:
        if not image.exists():
            raise FileNotFoundError(f"Scene image missing: {image}")

    # Estimate each scene's duration from its narration word count.
    word_counts = []
    for i, scene in enumerate(scenes, 1):
        segment = scene.get("narration_segment", "")
        if not isinstance(segment, str) or not segment.strip():
            raise ValueError(f"Scene {i} has no narration segment")
        word_counts.append(len(segment.split()))

    total_words = sum(word_counts)
    audio_duration = get_duration(AUDIO)
    scene_durations = [
        audio_duration * count / total_words
        for count in word_counts
    ]

    print("Estimated scene timing:")
    for i, (count, seconds) in enumerate(
        zip(word_counts, scene_durations), 1
    ):
        print(f"  Scene {i}: {count} words, {seconds:.2f}s")

    # Add transition time to the first four image inputs.
    # The xfade overlaps then keep total video length near audio length.
    input_durations = [
        seconds + (TRANSITION if i < 4 else 0)
        for i, seconds in enumerate(scene_durations)
    ]

    cmd = ["ffmpeg", "-y"]

    for image, seconds in zip(images, input_durations):
        cmd += [
            "-loop", "1",
            "-framerate", str(FPS),
            "-t", f"{seconds:.4f}",
            "-i", str(image),
        ]

    cmd += ["-i", str(AUDIO)]

    filters = []

    for i in range(5):
        filters.append(
            f"[{i}:v]"
            f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x081629,"
            f"setsar=1,fps={FPS},format=yuv420p,"
            f"settb=AVTB,setpts=PTS-STARTPTS[v{i}]"
        )

    previous = "[v0]"
    elapsed = scene_durations[0]

    for i in range(1, 5):
        output_label = f"[x{i}]"
        filters.append(
            f"{previous}[v{i}]"
            f"xfade=transition=fade:"
            f"duration={TRANSITION:.3f}:"
            f"offset={elapsed:.4f}"
            f"{output_label}"
        )
        previous = output_label

        if i < 4:
            elapsed += scene_durations[i]

    # Add the original transparent channel logo to every scene.
    logo = ROOT / "assets" / "branding" / "latestupdate24_logo.png"
    if not logo.exists():
        raise FileNotFoundError(f"Logo not found: {logo}")

    cmd += ["-i", str(logo)]

    filters.append(
        f"{previous}drawbox=x=0:y=1580:w=1080:h=340:color=0x06101F@0.88:t=fill[vband]"
    )
    filters.append(
        "[6:v]scale=210:-1,format=rgba,colorchannelmixer=aa=0.88[logo]"
    )
    filters.append(
        "[vband][logo]overlay=x=W-w-42:y=55:format=auto[vwatermark]"
    )

    subtitle_entries = parse_srt(SRT)
    current_label = "vwatermark"

    text_dir = OUT / "subtitle_text"
    text_dir.mkdir(parents=True, exist_ok=True)

    for idx, (start_time, end_time, caption) in enumerate(subtitle_entries, start=1):
        text_file = text_dir / f"caption_{idx:03d}.txt"
        text_file.write_text(caption, encoding="utf-8")

        safe_path = text_file.resolve().as_posix().replace(":", r"\:")
        next_label = "vout" if idx == len(subtitle_entries) else f"sub{idx}"

        filters.append(
            f"[{current_label}]drawtext=fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf':"
            f"textfile='{safe_path}':reload=0:fontsize=36:"
            f"fontcolor=white:borderw=2:bordercolor=black:"
            f"x=(w-text_w)/2:y=1680:"
            f"enable='between(t,{start_time:.3f},{end_time:.3f})'"
            f"[{next_label}]"
        )
        current_label = next_label

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", "5:a:0",
        "-t", f"{audio_duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(VIDEO),
    ]

    print(f"\nAudio duration: {audio_duration:.2f}s")
    print("Rendering V3 with narration-weighted scenes and fade transitions...")
    run(cmd)

    print(f"\nVideo saved: {VIDEO}")
    print(f"Video size: {VIDEO.stat().st_size:,} bytes")

def append_cta():
    """Append a 3-second CTA and pad narration audio to the end."""
    cta_image = SCENES_DIR / "scene_06_v11.png"
    if not cta_image.exists():
        raise FileNotFoundError(f"CTA image missing: {cta_image}")

    temp_video = OUT / "latestupdate24_shorts_v11_narration.mp4"

    # Preserve the rendered narration video under a separate filename.
    VIDEO.replace(temp_video)

    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(temp_video),
            "-loop", "1", "-framerate", str(FPS),
            "-t", "3", "-i", str(cta_image),
            "-filter_complex",
            (
                "[0:v]setsar=1,fps=30,format=yuv420p[v0];"
                "[1:v]scale=1080:1920,setsar=1,fps=30,"
                "format=yuv420p,trim=duration=3,setpts=PTS-STARTPTS[v1];"
                "[v0][v1]concat=n=2:v=1:a=0[v];"
                "[0:a:0]apad=pad_dur=3[a]"
            ),
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium",
            "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-t", f"{get_duration(temp_video) + 3:.3f}",
            "-movflags", "+faststart",
            str(VIDEO),
        ]
        run(cmd)
    except Exception:
        if VIDEO.exists():
            VIDEO.unlink()
        temp_video.replace(VIDEO)
        raise

    print(f"CTA appended with padded audio. Final video: {VIDEO}")


if __name__ == "__main__":
    main()
    append_cta()




















