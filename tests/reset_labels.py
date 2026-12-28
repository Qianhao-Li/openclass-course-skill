"""Exercise actual reset clicks. An inert button must never be credited for restoring a value."""

import html
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
from flow import browser


def demo(page, label, works):
    inner = f'<html><body><input id="knob" type="range" min="0" max="4" value="2"><button onclick="knob.value={2 if works else 1}">{label}</button></body></html>'
    page.write_text(
        '<article><iframe srcdoc="'
        + html.escape(inner, quote=True)
        + '"></iframe></article>'
    )
    return browser(dict(path=str(page), frameCount=1))["views"][0]["frames"][0][
        "sliders"
    ][0]["reset"]


def test():
    with TemporaryDirectory() as folder:
        f = Path(folder) / "example.html"
        assert demo(f, "复位 / Reset", True)
        assert demo(f, "Réinitialiser／Reset", True)
        assert demo(f, "重置", True)
        assert not demo(f, "Reset score", True)
        try:
            demo(f, "复位 / Reset", False)
        except ValueError as e:
            assert "reset" in str(e)
        else:
            raise AssertionError("inert reset button")
    print("Bilingual, single, unrelated and broken reset cases checked.")


if __name__ == "__main__":
    test()
