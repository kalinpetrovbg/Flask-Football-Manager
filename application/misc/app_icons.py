"""Generate square PWA/Android icons from the original PythonManager logo."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from PIL import Image

LOGO = Path(__file__).resolve().parents[1] / "static/images/pythonmanager-logo.webp"

@lru_cache(maxsize=3)
def icon_png(size, maskable=False):
    # Keep the original logo within the safe centre for adaptive cropping.
    with Image.open(LOGO) as original:
        logo = original.convert("RGBA")
    canvas = Image.new("RGBA", (size, size), "white")
    limit = round(size * (.64 if maskable else .86))
    logo.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo, ((size-logo.width)//2, (size-logo.height)//2))
    output = BytesIO()
    canvas.convert("RGB").save(output, format="PNG", optimize=True)
    return output.getvalue()
