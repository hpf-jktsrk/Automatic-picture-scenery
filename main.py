import sys
from pathlib import Path
from PIL import Image
from rembg import remove

inp = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else inp.with_name(inp.stem + "_white.png")

with open(inp, "rb") as f:
    cut = remove(f.read())

fg = Image.open(__import__("io").BytesIO(cut)).convert("RGBA")
bg = Image.new("RGBA", fg.size, (255, 255, 255, 255))
bg.paste(fg, mask=fg.split()[3])
bg.convert("RGB").save(out)
print(f"saved -> {out}")
