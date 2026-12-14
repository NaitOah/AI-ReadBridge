"""Keep GitHub's landing page, deep links and the actual English shortcut aligned."""
import re
from pathlib import Path

from ios.x_direct import x_direct

ROOT = Path(__file__).resolve().parents[1]


def test_english_entrypoints():
    english = (ROOT / "README.en.md").read_text()
    assert (ROOT / "README.md").read_text() == english
    assert (ROOT / "README.zh-CN.md").is_file()
    assert "X-Quick-Share-EN.shortcut" in english
    assert "X-Quick-Share.shortcut" not in english
    docs = [*ROOT.glob("*.en.md"), *(ROOT / "docs").glob("*.en.md")]
    for path in docs:
        assert not re.search(r"[\u3400-\u9fff]", path.read_text()), path.name
    guide = (ROOT / "docs/IPHONE.en.md").read_text()
    menus = [a["WFWorkflowActionParameters"]["WFMenuItems"]
             for a in x_direct(quick=True, lang="en")["WFWorkflowActions"]
             if "WFMenuItems" in a["WFWorkflowActionParameters"]]
    assert max(map(len, menus)) == 4
    for item in max(menus, key=len):
        assert item["WFValue"] in english and item["WFValue"] in guide
