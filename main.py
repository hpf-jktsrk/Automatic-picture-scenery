import argparse
import io
import sys
from pathlib import Path
from PIL import Image
from rembg import remove

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def parse_bg(spec: str) -> tuple[int, int, int]:
    s = spec.strip().lower()
    if s == "white":
        return (255, 255, 255)
    if s == "black":
        return (0, 0, 0)
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 6 and all(c in "0123456789abcdef" for c in s):
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    raise ValueError(f"invalid --bg value: {spec!r} (expected white/black/#RRGGBB)")


def cutout(src: Path) -> Image.Image:
    with open(src, "rb") as f:
        data = remove(f.read())
    return Image.open(io.BytesIO(data)).convert("RGBA")


def compose(fg: Image.Image, bg_image: Image.Image | None, bg_color: tuple[int, int, int] | None) -> Image.Image:
    if bg_image is not None:
        canvas = bg_image.convert("RGBA").resize(fg.size)
    else:
        canvas = Image.new("RGBA", fg.size, (*bg_color, 255))
    canvas.paste(fg, mask=fg.split()[3])
    return canvas


def output_path(src: Path, out_arg: Path | None, fmt: str, batch: bool) -> Path:
    ext = ".jpg" if fmt == "jpg" else ".png"
    if batch:
        out_dir = out_arg if out_arg is not None else src.parent / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir / (src.stem + ext)
    if out_arg is not None:
        if out_arg.suffix == "":
            out_arg.mkdir(parents=True, exist_ok=True)
            return out_arg / (src.stem + ext)
        out_arg.parent.mkdir(parents=True, exist_ok=True)
        return out_arg
    return src.with_name(src.stem + "_out" + ext)


def save(img: Image.Image, dst: Path, fmt: str) -> None:
    if fmt == "jpg":
        img.convert("RGB").save(dst, "JPEG", quality=92)
    else:
        img.save(dst, "PNG")


def collect_inputs(inp: Path) -> list[Path]:
    if inp.is_dir():
        return sorted(p for p in inp.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS)
    return [inp]


def main() -> int:
    ap = argparse.ArgumentParser(description="batch background switcher")
    ap.add_argument("input", type=Path, help="image file or folder")
    ap.add_argument("--bg", default="white", help="background color: white/black/#RRGGBB")
    ap.add_argument("--bg-image", type=Path, default=None, help="image file used as background (overrides --bg)")
    ap.add_argument("-o", "--output", type=Path, default=None, help="output file or folder")
    ap.add_argument("--format", choices=["png", "jpg"], default="png")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"input not found: {args.input}", file=sys.stderr)
        return 2

    bg_image = Image.open(args.bg_image) if args.bg_image else None
    bg_color = None if bg_image else parse_bg(args.bg)

    files = collect_inputs(args.input)
    if not files:
        print("no images found", file=sys.stderr)
        return 1

    batch = args.input.is_dir()
    ok = 0
    for src in files:
        try:
            fg = cutout(src)
            out_img = compose(fg, bg_image, bg_color)
            dst = output_path(src, args.output, args.format, batch)
            save(out_img, dst, args.format)
            print(f"saved -> {dst}")
            ok += 1
        except Exception as e:
            print(f"skip {src.name}: {e}", file=sys.stderr)

    print(f"done: {ok}/{len(files)}")
    return 0 if ok == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
