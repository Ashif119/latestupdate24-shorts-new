import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "output" / "draft_script.json"
OUT = ROOT / "assets" / "scenes"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1080, 1920
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def font(size, bold=False):
    try:
        return ImageFont.truetype(BOLD if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()

def wrap(text, limit=24):
    words = str(text).split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > limit and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines[:4]

def centered(draw, text, y, fnt, color):
    box = draw.textbbox((0, 0), text, font=fnt)
    draw.text(((W - (box[2] - box[0])) // 2, y), text,
              font=fnt, fill=color)

def main():
    if not SCRIPT.exists():
        raise FileNotFoundError(f"Missing script: {SCRIPT}")

    data = json.loads(SCRIPT.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])
    if len(scenes) != 5:
        raise ValueError(f"Expected exactly 5 scenes, got {len(scenes)}")

    for index, scene in enumerate(scenes, 1):
        img = Image.new("RGB", (W, H), "#081629")
        draw = ImageDraw.Draw(img)

        # Simple branded background, generated on the Ubuntu runner.
        for y in range(0, H, 8):
            ratio = y / H
            color = (8, int(22 + 20 * ratio), int(41 + 25 * ratio))
            draw.rectangle((0, y, W, min(y + 7, H)), fill=color)

        accent = "#55DFFF"
        centered(draw, "LATEST UPDATE 24", 105, font(38, True), accent)
        draw.rounded_rectangle((330, 180, 750, 190), radius=5, fill=accent)
        centered(draw, f"NEWS UPDATE  |  {index}/5", 285,
                 font(28, True), accent)

        visual = str(scene.get("visual_suggestion", "")).strip()
        headline = str(scene.get("on_screen_text", "")).strip()
        if not headline:
            headline = visual or str(data.get("title", "Latest Update"))

        lines = wrap(headline, 23)
        total_height = len(lines) * 105
        y = max(570, 850 - total_height // 2)

        draw.rounded_rectangle(
            (65, 510, 1015, 1220), radius=36,
            fill="#0B2038", outline="#37B8EB", width=3
        )

        for line in lines:
            centered(draw, line, y, font(58 if len(line) < 19 else 44, True),
                     "#FFFFFF")
            y += 105

        if visual and visual != headline:
            for line in wrap(visual, 42)[:2]:
                centered(draw, line, y + 20, font(25), accent)
                y += 42

        centered(draw, f"TECH  •  AI  •  ANDROID", 1430,
                 font(26, True), "#91B7D2")
        draw.rounded_rectangle((330, 1700, 750, 1710), radius=5, fill=accent)

        path = OUT / f"scene_{index:02d}.png"
        img.save(path)
        print(f"Created: {path}")

    print("Created five topic-based scenes.")

if __name__ == "__main__":
    main()
