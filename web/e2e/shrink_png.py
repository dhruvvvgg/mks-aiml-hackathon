"""Palette-quantise the screenshots (UI colours only, no photos) to keep docs/screenshots small."""
import sys
from pathlib import Path
from PIL import Image

for p in sorted(Path(sys.argv[1]).glob("*.png")):
    im = Image.open(p).convert("RGB").quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    im.save(p, optimize=True)
