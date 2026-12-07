"""The committed sample PDFs are exactly what the committed generator writes.

So every sample document's provenance can be checked: none was hand-made or
downloaded.
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_generator_reproduces_the_committed_pdfs(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "generate_synthetic_pdfs", ROOT / "scripts" / "generate_synthetic_pdfs.py"
    )
    assert spec is not None and spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    monkeypatch.setattr(generator, "OUT", tmp_path)
    generator.main()

    committed = sorted((ROOT / "fixtures" / "synthetic").glob("*.pdf"))
    assert [p.name for p in committed] == sorted(p.name for p in tmp_path.iterdir())
    for path in committed:
        assert (tmp_path / path.name).read_bytes() == path.read_bytes(), path.name
