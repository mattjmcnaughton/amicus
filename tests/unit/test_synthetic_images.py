"""The committed sample images are what the committed generator draws.

JPEG and HEIC encoders can change between library versions, so this compares
the decoded pixels (exactly for PNG, closely for lossy formats) and the text
embedded for the stub model, not the bytes.
"""

import importlib.util
from pathlib import Path

import pillow_heif
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
SUFFIXES = (".png", ".jpg", ".heic")

pillow_heif.register_heif_opener()


def _generator():
    spec = importlib.util.spec_from_file_location(
        "generate_synthetic_images", ROOT / "scripts" / "generate_synthetic_images.py"
    )
    assert spec is not None and spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    return generator


def test_generator_reproduces_the_committed_images(tmp_path, monkeypatch):
    generator = _generator()
    monkeypatch.setattr(generator, "OUT", tmp_path)
    generator.main()

    committed = sorted(
        p for p in (ROOT / "fixtures" / "synthetic").iterdir() if p.suffix in SUFFIXES
    )
    assert [p.name for p in committed] == sorted(p.name for p in tmp_path.iterdir())
    for path in committed:
        assert path.stat().st_size < 200_000, path.name
        with Image.open(path) as old, Image.open(tmp_path / path.name) as new:
            assert (old.format, old.size) == (new.format, new.size), path.name
            text = old.getexif().get(generator.DESCRIPTION)
            assert text == new.getexif().get(generator.DESCRIPTION), path.name
            assert str(text).startswith(generator.MARKER + "\n"), path.name
            diff = ImageChops.difference(old.convert("RGB"), new.convert("RGB"))
            worst = max(ImageStat.Stat(diff).mean)
            assert worst == 0 if path.suffix == ".png" else worst < 2, path.name
