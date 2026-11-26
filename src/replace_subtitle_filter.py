from pathlib import Path

p = Path("src/render_video_v8.py")
s = p.read_text(encoding="utf-8-sig")

start = s.index('    filters.append(\n        f"{previous}drawbox=')
end = s.index('\n    cmd += [', start)

new = r'''    filters.append(
        f"{previous}drawbox=x=0:y=1580:w=1080:h=340:color=0x06101F@0.88:t=fill[vband]"
    )

    subtitle_entries = parse_srt(SRT)
    current_label = "vband"

    text_dir = OUT / "subtitle_text"
    text_dir.mkdir(parents=True, exist_ok=True)

    for idx, (start_time, end_time, caption) in enumerate(subtitle_entries, start=1):
        text_file = text_dir / f"caption_{idx:03d}.txt"
        text_file.write_text(caption, encoding="utf-8")

        safe_path = text_file.resolve().as_posix().replace(":", r"\:")
        next_label = "vout" if idx == len(subtitle_entries) else f"sub{idx}"

        filters.append(
            f"[{current_label}]drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':"
            f"textfile='{safe_path}':reload=0:fontsize=36:"
            f"fontcolor=white:borderw=2:bordercolor=black:"
            f"x=(w-text_w)/2:y=1680:"
            f"enable='between(t,{start_time:.3f},{end_time:.3f})'"
            f"[{next_label}]"
        )
        current_label = next_label
'''

s = s[:start] + new + s[end:]
p.write_text(s, encoding="utf-8")
print("Updated subtitle chain. Total subtitle entries:", len(parse_srt(Path("output/subtitles.srt"))))
