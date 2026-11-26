import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
ASSETS = ROOT / "assets" / "scenes"

AUDIO = OUT / "voiceover.mp3"
SRT = OUT / "subtitles.srt"
SCRIPT = OUT / "draft_script.json"
VIDEO = OUT / "latestupdate24_shorts_v2.mp4"

WIDTH, HEIGHT, FPS = 1080, 1920, 30

def run(cmd):
    subprocess.run(cmd, check=True, cwd=ROOT)

def duration_of(path):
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

def main():
    required = [AUDIO, SRT, SCRIPT] + [
        ASSETS / f"scene_{i:02d}.png" for i in range(1, 6)
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing files:\n" + "\n".join(missing))

    data = json.loads(SCRIPT.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])
    if len(scenes) != 5:
        raise ValueError(f"Expected 5 scenes; found {len(scenes)}")

    duration = duration_of(AUDIO)
    scene_duration = duration / 5

    cmd = ["ffmpeg", "-y"]

    # Add each scene graphic as an image input.
    for i in range(1, 6):
        cmd += ["-loop", "1", "-framerate", str(FPS),
                "-i", str(ASSETS / f"scene_{i:02d}.png")]

    cmd += ["-i", str(AUDIO)]

    filters = []
    for i in range(5):
        start = i * scene_duration
        end = (i + 1) * scene_duration
        filters.append(
            f"[{i}:v]scale={WIDTH}:{HEIGHT},"
            f"setsar=1,fps={FPS},"
            f"trim=duration={scene_duration:.4f},"
            f"setpts=PTS-STARTPTS[v{i}]"
        )

    # Concatenate scene images into one video stream.
    concat_inputs = "".join(f"[v{i}]" for i in range(5))
    filters.append(
        f"{concat_inputs}concat=n=5:v=1:a=0[base]"
    )

    # Burn in subtitles. Relative path avoids Windows drive-letter parsing issues.
    filters.append(
        "[base]subtitles=output/subtitles.srt:"
        "force_style='FontName=Arial,FontSize=22,"
        "Outline=2,Shadow=1,Alignment=2,MarginV=180'[vout]"
    )

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", "5:a:0",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(VIDEO),
    ]

    print(f"Scene count: {len(scenes)}")
    print(f"Audio duration: {duration:.2f}s")
    print("Rendering Version 2 with scene graphics and subtitles...")
    run(cmd)

    print(f"\nVideo saved: {VIDEO}")
    print(f"Video size: {VIDEO.stat().st_size:,} bytes")

if __name__ == "__main__":
    main()
