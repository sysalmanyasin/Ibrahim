"""The app icon: the official logo, resized (never cropped) from assets/branding."""
import functools
import os

BRAND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "brand")


@functools.lru_cache
def png(size):
    with open(os.path.join(BRAND_DIR, f"logo-{size}.png"), "rb") as f:
        return f.read()
