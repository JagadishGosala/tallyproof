"""Preprocessing and quality metrics (REQ-04–REQ-06; SPEC Rev-33). Gate: AC-03, AC-04."""

import pytest
from PIL import Image, ImageDraw

from builders import A4, BLOCK, image, save_image
from tallyproof import config
from tallyproof.preprocess import ImageDecodeError, crop_box, prepare


def run(tmp_path, kind, size=None):
    source = save_image(tmp_path, "in.jpg" if kind == "exif6" else "in.png", kind, size)
    prepared = prepare(source, tmp_path / "out")
    with Image.open(prepared.png_path) as result:
        assert result.format == "PNG"
        return prepared, result.copy()


def test_constants():
    """Rev-33, Rev-36."""
    assert (config.CROP_DARK_DELTA, config.CROP_MIN_DARK_FRACTION) == (60, 0.005)
    assert (config.CROP_MARGIN_FRACTION, config.CROP_EDGE_IGNORE_FRACTION) == (0.02, 0.01)
    assert (config.OCR_THREADS, config.MAX_LONG_EDGE) == (6, 2576)
    assert config.PREPROCESS_VERSION


def test_exif_rotation(tmp_path):
    """AC-03."""
    _, result = run(tmp_path, "exif6")
    assert result.size == (600, 800)


@pytest.mark.parametrize("kind", ["page_with_block", "page_with_edge_line"])
def test_page_is_cropped_to_the_block(tmp_path, kind):
    """AC-03: the block plus a 2% margin of the page on each side; the edge line is ignored."""
    margin_x, margin_y = round(A4[0] * 0.02), round(A4[1] * 0.02)
    _, result = run(tmp_path, kind)
    assert result.size == (BLOCK[0] + 2 * margin_x, BLOCK[1] + 2 * margin_y)


def test_long_edge_is_limited(tmp_path):
    """AC-03."""
    _, result = run(tmp_path, "blank", (1000, 6000))
    assert max(result.size) == 2576 and result.size == (429, 2576)


def test_small_image_keeps_its_size(tmp_path):
    """AC-03: never upscaled."""
    _, result = run(tmp_path, "blank", (800, 600))
    assert result.size == (800, 600)


def test_no_box_means_no_crop():
    """REQ-04."""
    assert crop_box(image("blank", (300, 200))) == (0, 0, 300, 200)


def test_specks_do_not_widen_the_box():
    """Rev-33: the box is found on a median-filtered copy."""
    page = image("page_with_block")
    expected = crop_box(page)
    draw = ImageDraw.Draw(page)
    for y in range(100, 3400, 7):
        draw.point((200, y), fill="black")  # one-pixel dots, enough for the fraction without a filter
    assert crop_box(page) == expected


def test_faint_background_is_not_content():
    """Rev-33: dark means more than CROP_DARK_DELTA below the median."""
    page = Image.new("L", (500, 500), 240)
    ImageDraw.Draw(page).rectangle((100, 100, 399, 399), fill=185)  # 55 below the median
    assert crop_box(page) == (0, 0, 500, 500)
    ImageDraw.Draw(page).rectangle((200, 200, 299, 299), fill=170)  # 70 below
    assert crop_box(page) == (190, 190, 310, 310)


def test_crop_is_taken_from_the_unfiltered_image(tmp_path):
    """Rev-33: a single dark pixel inside the box survives into the output."""
    page = image("receipt")
    page.putpixel((200, 90), (0, 0, 0))  # between two printed bars
    page.save(tmp_path / "in.png")
    prepared = prepare(tmp_path / "in.png", tmp_path / "out")
    left, top, _, _ = crop_box(page)
    with Image.open(prepared.png_path) as result:
        assert result.getpixel((200 - left, 90 - top))[0] < 40


def test_auto_contrast(tmp_path):
    """REQ-04: the darkest and lightest tones are stretched."""
    page = Image.new("RGB", (400, 400), (151, 151, 151))
    ImageDraw.Draw(page).rectangle((50, 50, 349, 349), fill=(100, 100, 100))
    page.save(tmp_path / "in.png")
    with Image.open(prepare(tmp_path / "in.png", tmp_path / "out").png_path) as result:
        extremes = result.convert("L").getextrema()
    assert extremes == (0, 255)


def test_transparent_background_becomes_white(tmp_path):
    page = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(page).rectangle((80, 80, 119, 119), fill=(0, 0, 0, 255))
    page.save(tmp_path / "in.png")
    with Image.open(prepare(tmp_path / "in.png", tmp_path / "out").png_path) as result:
        assert result.mode == "RGB" and result.getpixel((0, 0)) == (255, 255, 255)


def test_blank_quality(tmp_path):
    """AC-04."""
    prepared, result = run(tmp_path, "blank")
    quality = prepared.quality
    assert (quality.contrast, quality.sharpness) == (0.0, 0.0)
    assert (quality.content_width, quality.content_height) == result.size


def test_quality_of_content(tmp_path):
    """REQ-05: content size is the cropped size before downscaling; metrics have one decimal."""
    prepared, result = run(tmp_path, "noise", (3000, 3000))
    quality = prepared.quality
    assert (quality.content_width, quality.content_height) == (3000, 3000)
    assert result.size == (2576, 2576)
    for value in (quality.sharpness, quality.contrast):
        assert value > 0 and round(value, 1) == value


@pytest.mark.parametrize("content", [b"", b"this is not an image", b"\x89PNG\r\n\x1a\n truncated"])
def test_undecodable_file(tmp_path, content):
    """REQ-06."""
    (tmp_path / "bad.png").write_bytes(content)
    with pytest.raises(ImageDecodeError, match="could not be opened as an image"):
        prepare(tmp_path / "bad.png", tmp_path / "out")


def test_same_name_different_extension_do_not_collide(tmp_path):
    first = save_image(tmp_path, "r.png", "blank")
    second = save_image(tmp_path, "r.jpg", "receipt")
    out = tmp_path / "out"
    assert prepare(first, out).png_path != prepare(second, out).png_path
