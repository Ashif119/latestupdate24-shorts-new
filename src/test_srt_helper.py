from pathlib import Path
from render_video_v8 import parse_srt

entries = parse_srt(Path("output/subtitles.srt"))
print("Subtitle entries:", len(entries))
for item in entries[:3]:
    print(item)
