"""Generate cyrrus.ico from the cyrrus/web/assets/favicon.svg design."""
from __future__ import annotations

import sys
from pathlib import Path


def build_icon(out_path: Path) -> None:
    from PIL import Image, ImageDraw

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square (#0b6fa8), matching favicon.svg rx=8 on 32x32 -> r=64 on 256x256
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=64, fill=(11, 111, 168, 255))

    # Cloud silhouette scaled 8x from favicon.svg (32x32 -> 256x256)
    s = 8
    white = (255, 255, 255, 255)
    # Base rectangle + circles forming the cloud
    draw.rectangle([9 * s, 11 * s, 23 * s, 19 * s], fill=white)
    draw.ellipse([5 * s, 9 * s, 15 * s, 19 * s], fill=white)
    draw.ellipse([10 * s, 5.5 * s, 22 * s, 17.5 * s], fill=white)
    draw.ellipse([16 * s, 11 * s, 24 * s, 19 * s], fill=white)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        out_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (256, 256)],
    )


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("cyrrus.ico")
    build_icon(target)
    print(f"Wrote {target} ({target.stat().st_size} bytes)")
