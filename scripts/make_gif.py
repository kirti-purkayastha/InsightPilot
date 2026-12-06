"""Build assets/demo.gif from the page screenshots: `python scripts/make_gif.py`."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FRAMES = [
    "overview",
    "explore",
    "forecasts",
    "statistics_spc",
    "statistics_rates",
    "ask_docs",
    "brief",
    "overview_macro",
]
WIDTH, HEIGHT = 1200, 834  # crop each full-page shot to its top (viewport) area


def main() -> None:
    frames = []
    for name in FRAMES:
        img = Image.open(ASSETS / f"{name}.png").convert("RGB")
        scale = WIDTH / img.width
        img = img.resize((WIDTH, round(img.height * scale)), Image.Resampling.LANCZOS)
        frames.append(
            img.crop((0, 0, WIDTH, HEIGHT)).quantize(colors=128, dither=Image.Dither.NONE)
        )
    frames[0].save(
        ASSETS / "demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=2600,
        loop=0,
        optimize=True,
    )
    print(f"wrote {ASSETS / 'demo.gif'} ({(ASSETS / 'demo.gif').stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
