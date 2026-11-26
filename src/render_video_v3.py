import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
SCENES_DIR = ROOT / "assets" / "scenes"

AUDIO = OUT / "voiceover.mp3"
SRT = OUT / "subtitles.srt"
SCRIPT = OUT / "draft_script.json"
VIDEO = OUT / "latestupdate24_shorts_v7.mp4"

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

    filters.append(
        f"{previous}drawbox=x=0:y=1580:w=1080:h=260:color=0x06101F@0.88:t=fill,"
        "subtitles=output/subtitles.srt:"
        "force_style='FontName=Arial,FontSize=12,"
        "Outline=1,Shadow=0,Alignment=2,MarginV=35'[vout]"
    )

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


if __name__ == "__main__":
    main()









