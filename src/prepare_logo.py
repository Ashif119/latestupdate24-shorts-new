from PIL import Image

source = "assets/branding/latestupdate24_logo.jpg"
target = "assets/branding/latestupdate24_logo.png"

img = Image.open(source).convert("RGBA")
pixels = img.load()

for y in range(img.height):
    for x in range(img.width):
        r, g, b, a = pixels[x, y]
        # Remove near-white background while preserving red and black logo
        whiteness = min(r, g, b)
        if r > 238 and g > 238 and b > 238:
            pixels[x, y] = (r, g, b, 0)
        elif r > 220 and g > 220 and b > 220 and min(r, g, b) > 210:
            pixels[x, y] = (r, g, b, 0)

bbox = img.getbbox()
if bbox:
    img = img.crop(bbox)

img.save(target)
print("Transparent logo saved:", target, img.size)
