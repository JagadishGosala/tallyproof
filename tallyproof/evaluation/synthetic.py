"""The two images that hold nothing to read (REQ-48): one blank, one noise, from a fixed seed.

They are generated once and committed:
    uv run python -c "from tallyproof import config; from tallyproof.evaluation.synthetic import \
write_synthetic; write_synthetic(config.SYNTHETIC_DIR)"
"""

from pathlib import Path

import numpy as np
from PIL import Image

from tallyproof import config


def blank_image() -> Image.Image:
    return Image.new("RGB", config.SYNTHETIC_SIZE, "white")


def noise_image() -> Image.Image:
    width, height = config.SYNTHETIC_SIZE
    pixels = np.random.default_rng(config.SYNTHETIC_SEED).integers(0, 256, (height, width), dtype=np.uint8)
    return Image.fromarray(pixels)  # grey: one channel


def write_synthetic(folder: Path) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, image in (("blank.png", blank_image()), ("noise.png", noise_image())):
        image.save(folder / name, format="PNG")
        written.append(folder / name)
    return written
