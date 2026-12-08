#!/usr/bin/env python3
"""Make the app's icons from reps's drawings (web/icons.py), so there is one set of glyphs.

    cd ../reps && uv run python ../reps-ios/tools/icons.py

Each becomes a template image in Reps/Assets.xcassets (vector, tinted with the text's colour):
"icon-<name>", "logo-bars" (the dumbbell, for the app's tile), and the home-screen icon (PNG).
"""

import json
from pathlib import Path

from reps.web.icons import DUMBBELL, PATHS, icon_png

ASSETS = Path(__file__).resolve().parent.parent / "Reps" / "Assets.xcassets"
STROKED = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" '
           'fill="none" stroke="#000" stroke-width="1.9" stroke-linecap="round" '
           'stroke-linejoin="round">{}</svg>')


def kept(name: str, svg: str, template: bool) -> None:
    folder = ASSETS / f"{name}.imageset"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.svg").write_text(svg)
    properties = {"preserves-vector-representation": True}
    if template:
        properties["template-rendering-intent"] = "template"
    (folder / "Contents.json").write_text(json.dumps({
        "images": [{"filename": f"{name}.svg", "idiom": "universal"}],
        "info": {"author": "reps-ios tools/icons.py", "version": 1},
        "properties": properties,
    }, indent=2) + "\n")


def main() -> None:
    for old in ASSETS.glob("icon-*.imageset"):
        for each in old.iterdir():
            each.unlink()
        old.rmdir()
    for name, inside in PATHS.items():
        kept(f"icon-{name}", STROKED.format(inside), template=True)
    bars = "".join(
        f'<rect x="{left * 24:.3f}" y="{top * 24:.3f}" width="{(right - left) * 24:.3f}" '
        f'height="{(bottom - top) * 24:.3f}" rx="{radius * 24:.3f}"/>'
        for left, top, right, bottom, radius in DUMBBELL)
    # The top bar's heart is filled: it beats.
    kept("icon-heart-fill", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
         f'width="24" height="24" fill="#000">{PATHS["heart"]}</svg>', template=True)
    # The bars alone, as a template: the app puts them on its accent tile.
    kept("logo-bars", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" '
         f'height="24" fill="#000">{bars}</svg>', template=True)
    (ASSETS / "AppIcon.appiconset" / "icon-1024.png").write_bytes(icon_png(1024))
    print(len(PATHS), "icons, the logo's dumbbell, and the home-screen icon")


if __name__ == "__main__":
    main()
