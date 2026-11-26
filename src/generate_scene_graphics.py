from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math
import random

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "scenes"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 1080, 1920
FONT = "C:/Windows/Fonts/arial.ttf"
BOLD = "C:/Windows/Fonts/arialbd.ttf"

def get_font(size, bold=False):
    try:
        return ImageFont.truetype(BOLD if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()

def make_scene(number, eyebrow, headline, subtitle, footer, accent="#55DFFF"):
    img = Image.new("RGB", (W, H), "#081629")
    px = img.load()

    # Background glow
    for y in range(H):
        for x in range(W):
            g = max(0, 1 - math.sqrt(((x-540)/850)**2 +
                                    ((y-850)/1200)**2))
            px[x, y] = (8, int(22+27*g), int(41+45*g))

    draw = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(number * 17)
    points = [(rng.randint(45, 1035), rng.randint(270, 1550))
              for _ in range(38)]

    for i, p in enumerate(points):
        for q in sorted(points[:i] + points[i+1:],
                        key=lambda q: (q[0]-p[0])**2+(q[1]-p[1])**2)[:2]:
            draw.line((*p, *q), fill=(47, 172, 235, 38), width=2)
        draw.ellipse((p[0]-4, p[1]-4, p[0]+4, p[1]+4),
                     fill=(74, 208, 255, 130))

    def center(text, y, size, color, bold=False):
        f = get_font(size, bold)
        box = draw.textbbox((0, 0), text, font=f)
        x = (W - (box[2]-box[0])) // 2
        draw.text((x, y), text, font=f, fill=color)

    center("LATEST UPDATE 24", 125, 38, accent, True)
    draw.rounded_rectangle((350, 192, 730, 200), radius=4,
                           fill=accent)
    center(eyebrow.upper(), 380, 34, accent, True)

    # Headline panel
    draw.rounded_rectangle((70, 570, 1010, 1160), radius=40,
                           fill=(5, 21, 40, 225),
                           outline=(65, 185, 240, 160), width=3)

    lines = headline.split("|")
    y = 700 if len(lines) <= 2 else 640
    for line in lines:
        center(line, y, 65 if len(line) < 20 else 49,
               "#FFFFFF", True)
        y += 95

    center(subtitle, 1010, 31, accent, True)

    draw.rounded_rectangle((100, 1240, 980, 1435), radius=28,
                           fill=(11, 39, 66, 220),
                           outline=(57, 178, 235, 130), width=2)
    center(footer, 1310, 29, "#D1E9FA")

    center("TECH • AI • DIGITAL ECONOMY", 1540, 24, "#91B7D2")
    draw.rounded_rectangle((330, 1700, 750, 1710), radius=5,
                           fill=accent)

    path = OUT / f"scene_{number:02d}.png"
    img.save(path)
    print(f"Created: {path}")

# Scene 1 — retain the same visual style
make_scene(1, "Southeast Asia", "$368 BILLION",
           "2026 GMV PROJECTION",
           "Gross merchandise value")

# Scene 2 — company names, text-only; no unofficial logos
make_scene(2, "Regional technology report",
           "GOOGLE  •  TEMASEK|BAIN & COMPANY",
           "REPORT ANNOUNCEMENT",
           "e-Conomy SEA 2026")

# Scene 3 — report title
make_scene(3, "2026 edition",
           "e-Conomy SEA|2026 REPORT",
           "BUILDING THE INTELLIGENT ECONOMY",
           "Read the original report")

# Scene 4 — digital infrastructure
make_scene(4, "The digital economy",
           "DATA CENTERS|DIGITAL SERVICES",
           "CONNECTED DIGITAL SECTORS",
           "Technology powering online services")

# Scene 5 — branded outro
make_scene(5, "Stay informed",
           "LATEST UPDATE|24",
           "TECH • AI • ANDROID • FINANCE",
           "Subscribe for more updates")

print("\nAll 5 scene graphics generated.")
