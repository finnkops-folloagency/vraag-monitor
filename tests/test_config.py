import pytest

from vraagmonitor.config import laad, laad_alle


def test_sets_in_repo_zijn_geldig():
    assert any(s.id == "fishstorexl-paa" for s in laad_alle("sets"))


def test_fouten_worden_gemeld(tmp_path):
    p = tmp_path / "x.yml"
    p.write_text("klant: X\nsite: www.x.nl\ngsc_property: a\nsheet_id: b\n")
    with pytest.raises(ValueError, match="https"):
        laad(p)
    p.write_text("klant: X\nsite: https://x.nl\ngsc_property: a\nsheet_id: b\ntypfout: 1\n")
    with pytest.raises(ValueError, match="onbekende velden"):
        laad(p)
    p.write_text("klant: X\nsite: https://x.nl\ngsc_property: a\nsheet_id: b\ntabbladen: {foo: bar}\n")
    with pytest.raises(ValueError, match="tabbladen"):
        laad(p)
