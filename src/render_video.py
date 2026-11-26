import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
SCRIPT_FILE = OUTPUT / "draft_script.json"
AUDIO_FILE = OUTPUT / "voiceover.mp3"
SRT_FILE = OUTPUT / "subtitles.srt"
VIDEO_FILE = OUTPUT / "latestupdate24_shorts.mp4"

WIDTH = 1080
HEIGHT = 1920
FPS = 30


def run(command):
    subprocess.run(command, check=True, cwd=ROOT)


def get_duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def escape_drawtext(text):
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("\n", " ")
    )


def main():
    for path in (SCRIPT_FILE, AUDIO_FILE, SRT_FILE):
        if not path.exists():
            raise FileNotFoundError(f"Required file missing: {path}")

    data = json.loads(SCRIPT_FILE.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])

    if not isinstance(scenes, list) or not 4 <= len(scenes) <= 7:
        raise ValueError("Draft must contain between 4 and 7 scenes.")

    for number, scene in enumerate(scenes, start=1):
        for field in ("narration_segment", "visual_suggestion", "on_screen_text"):
            if not isinstance(scene.get(field), str) or not scene[field].strip():
                raise ValueError(f"Scene {number} has empty field: {field}")

    duration = get_duration(AUDIO_FILE)
    scene_duration = duration / len(scenes)

    # Use a generated gradient background and scene title cards.
    filters = [
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase",
        f"crop={WIDTH}:{HEIGHT}",
        f"fps={FPS}",
        "format=yuv420p",
    ]

    for index, scene in enumerate(scenes):
        start = index * scene_duration
        end = (index + 1) * scene_duration
        title = escape_drawtext(scene["on_screen_text"])

        filters.append(
            "drawtext="
            f"text='{title}':"
            "fontfile='C\:/Windows/Fonts/arial.ttf':"
            "fontcolor=white:"
            "fontsize=64:"
            "line_spacing=18:"
            "x=(w-text_w)/2:"
            "y=(h-text_h)/2:"
            "box=1:"
            "boxcolor=black@0.45:"
            "boxborderw=36:"
            f"enable='between(t,{start:.3f},{end:.3f})'"
        )

    srt_path = "output/subtitles.srt"
    filters.append(f"subtitles='{srt_path}':force_style='FontName=Arial,FontSize=22,Outline=2,Shadow=1,Alignment=2,MarginV=180'")

    filter_graph = ",".join(filters)

    command = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c=0x10243A:s={WIDTH}x{HEIGHT}:r={FPS}:d={duration:.3f}",
        "-i", str(AUDIO_FILE),
        "-vf", filter_graph,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(VIDEO_FILE),
    ]

    print(f"Scenes: {len(scenes)}")
    print(f"Audio duration: {duration:.2f}s")
    print("Rendering vertical video...")
    run(command)

    print(f"Video saved: {VIDEO_FILE}")
    print(f"Video size: {VIDEO_FILE.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()



