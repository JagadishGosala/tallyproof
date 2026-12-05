"""Orientation, crop, contrast, resize and quality metrics (REQ-04–REQ-06; SPEC Rev-33).

Quality metrics are measured on the cropped content, before auto-contrast and downscaling.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from tallyproof import config
from tallyproof.models import Quality


class ImageDecodeError(Exception):
    """The file cannot be decoded as an image."""


@dataclass(frozen=True)
class PreparedImage:
    png_path: Path
    quality: Quality


def _load(source: Path) -> Image.Image:
    """The first frame, upright, as RGB on a white background."""
    try:
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageDecodeError("could not be opened as an image") from exc
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    return image.convert("RGB")


def crop_box(image: Image.Image) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the content, or the whole image if none is found."""
    filtered = np.asarray(image.convert("L").filter(ImageFilter.MedianFilter(3)), dtype=np.int16)
    height, width = filtered.shape
    dark = filtered < np.median(filtered) - config.CROP_DARK_DELTA
    edge_y = round(height * config.CROP_EDGE_IGNORE_FRACTION)
    edge_x = round(width * config.CROP_EDGE_IGNORE_FRACTION)
    inner = dark[edge_y : height - edge_y, edge_x : width - edge_x]
    rows = np.flatnonzero(inner.mean(axis=1) >= config.CROP_MIN_DARK_FRACTION)
    columns = np.flatnonzero(inner.mean(axis=0) >= config.CROP_MIN_DARK_FRACTION)
    if not rows.size or not columns.size:
        return (0, 0, width, height)
    margin_y = round(height * config.CROP_MARGIN_FRACTION)
    margin_x = round(width * config.CROP_MARGIN_FRACTION)
    return (
        max(0, int(columns[0]) + edge_x - margin_x),
        max(0, int(rows[0]) + edge_y - margin_y),
        min(width, int(columns[-1]) + edge_x + 1 + margin_x),
        min(height, int(rows[-1]) + edge_y + 1 + margin_y),
    )


def _quality(content: Image.Image) -> Quality:
    grey = np.asarray(content.convert("L"), dtype=np.float64)
    laplacian = (
        grey[:-2, 1:-1] + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:] - 4 * grey[1:-1, 1:-1]
    )
    return Quality(
        content_width=content.width,
        content_height=content.height,
        sharpness=round(float(laplacian.var()), 1) if laplacian.size else 0.0,
        contrast=round(float(grey.std()), 1),
    )


def prepare(source: Path, out_dir: Path) -> PreparedImage:
    """Write the preprocessed PNG into `out_dir` and return it with its quality metrics."""
    source, out_dir = Path(source), Path(out_dir)
    image = _load(source)
    content = image.crop(crop_box(image))
    quality = _quality(content)
    result = ImageOps.autocontrast(content, preserve_tone=True)
    result.thumbnail((config.MAX_LONG_EDGE, config.MAX_LONG_EDGE), Image.Resampling.LANCZOS)  # never upscales
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{source.name}.png"
    result.save(target, format="PNG")
    return PreparedImage(png_path=target, quality=quality)
