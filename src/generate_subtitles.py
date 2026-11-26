import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_FILE = ROOT / "output" / "draft_script.json"
AUDIO_FILE = ROOT / "output" / "voiceover.mp3"
SRT_FILE = ROOT / "output" / "subtitles.srt"


def get_audio_duration(path):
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


def to_srt_time(seconds):
    milliseconds = round(seconds * 1000)
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return (
        f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"
    )


def split_narration(text, max_words=7):
    words = text.split()
    chunks = []
    current = []

    for word in words:
        current.append(word)
        has_sentence_end = bool(re.search(r"[.!?।]$", word))

        if len(current) >= max_words or (
            has_sentence_end and len(current) >= 3
        ):
            chunks.append(" ".join(current))
            current = []

    if current:
        chunks.append(" ".join(current))

    return chunks


def main():
    if not SCRIPT_FILE.exists() or not AUDIO_FILE.exists():
        raise FileNotFoundError(
            "Draft script or voiceover missing. Generate both first."
        )

    data = json.loads(SCRIPT_FILE.read_text(encoding="utf-8"))
    narration = data.get("narration", "").strip()

    if not narration:
        raise ValueError("Narration is empty.")

    duration = get_audio_duration(AUDIO_FILE)
    chunks = split_narration(narration)

    # Slightly overlap neither captions nor the end of the audio.
    total_weight = sum(len(chunk.split()) for chunk in chunks)
    cursor = 0.0
    entries = []

    for index, chunk in enumerate(chunks, start=1):
        weight = len(chunk.split()) / total_weight
        end = min(duration, cursor + duration * weight)

        entries.append(
            f"{index}\n"
            f"{to_srt_time(cursor)} --> {to_srt_time(end)}\n"
            f"{chunk}\n"
        )
        cursor = end

    SRT_FILE.write_text("\n".join(entries), encoding="utf-8-sig")
    print(f"Audio duration: {duration:.3f} seconds")
    print(f"Subtitle segments: {len(entries)}")
    print(f"Subtitles saved: {SRT_FILE}")


if __name__ == "__main__":
    main()
