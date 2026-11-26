from pathlib import Path
import sys

sys.path.insert(0, "src")
from render_video_v8 import parse_srt

out = Path("output/subtitle_text")
out.mkdir(parents=True, exist_ok=True)

entries = parse_srt(Path("output/subtitles.srt"))

for idx, (start, end, caption) in enumerate(entries, start=1):
    (out / f"caption_{idx:03d}.txt").write_text(caption, encoding="utf-8")

print("Subtitle files created:", len(entries))
print("First caption:", (out / "caption_001.txt").read_text(encoding="utf-8"))
