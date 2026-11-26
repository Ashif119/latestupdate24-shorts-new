from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "scenes" / "scene_06_v11.png"
LOGO = ROOT / "assets" / "branding" / "latestupdate24_logo.png"
W, H = 1080, 1920

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()

def center(draw, text, y, fnt, color):
    box = draw.textbbox((0, 0), text, font=fnt)
    draw.text(((W - (box[2] - box[0])) // 2, y), text,
              font=fnt, fill=color)

def main():
    img = Image.new("RGB", (W, H), "#081629")
    draw = ImageDraw.Draw(img)

    center(draw, "LATEST UPDATE 24", 420,
           get_font(BOLD, 48), "#55DFFF")
    center(draw, "STAY INFORMED", 700,
           get_font(BOLD, 76), "#FFFFFF")
    center(draw, "TECH  •  AI  •  ANDROID  •  FINANCE", 850,
           get_font(FONT, 29), "#55DFFF")
    draw.rounded_rectangle((140, 1040, 940, 1200), radius=36,
                           fill="#55DFFF")
    center(draw, "SUBSCRIBE FOR MORE", 1085,
           get_font(BOLD, 38), "#081629")
    center(draw, "News that keeps you updated", 1300,
           get_font(FONT, 30), "#D1E9FA")

    if not LOGO.exists():
        raise FileNotFoundError(f"Required logo missing: {LOGO}")

    logo = Image.open(LOGO).convert("RGBA")
    logo.thumbnail((420, 180), Image.Resampling.LANCZOS)
    img_rgba = img.convert("RGBA")
    img_rgba.alpha_composite(
        logo, ((W - logo.width) // 2, 1450)
    )
    img_rgba.convert("RGB").save(OUT)
    print(f"Created CTA: {OUT}")

if __name__ == "__main__":
    main()
