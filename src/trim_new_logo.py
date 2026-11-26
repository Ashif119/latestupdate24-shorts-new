from PIL import Image

src = "assets/branding/latestupdate24_logo_new.png"
dst = "assets/branding/latestupdate24_logo_trimmed.png"

img = Image.open(src).convert("RGBA")
alpha = img.getchannel("A")
bbox = alpha.getbbox()

if not bbox:
    raise SystemExit("Logo transparent/empty hai.")

img.crop(bbox).save(dst)
print("Trimmed transparent logo saved:", dst)
print("Size:", Image.open(dst).size)
