"""llms.txt (llmstxt.org): shape, links that resolve, and the facts it states."""

import re
from pathlib import Path

from parlamento_aberto import release

ROOT = Path(__file__).parents[1]
FILE = ROOT / "llms.txt"
BLOB = "https://github.com/rfsbraz/parlamento-aberto/blob/main/"
ITEM = re.compile(r"^- \[[^\]]+\]\((https://[^)\s]+)\)(: .+)?$")


def lines() -> list[str]:
    return FILE.read_text(encoding="utf-8").splitlines()


def test_shape_follows_llmstxt_org():
    ls = lines()
    assert re.fullmatch(r"# \S.*", ls[0])
    assert re.fullmatch(r"> \S.*", ls[2])
    assert sum(1 for line in ls if line.startswith("# ")) == 1
    items = [line for line in ls if line.startswith("- [")]
    assert items
    assert all(ITEM.match(line) for line in items)


def test_repo_links_point_at_files_that_exist():
    targets = [
        m.group(1) for line in lines() if (m := ITEM.match(line)) and m.group(1).startswith(BLOB)
    ]
    assert targets
    missing = [t for t in targets if not (ROOT / t.removeprefix(BLOB)).exists()]
    assert missing == []


def test_every_mart_has_its_dictionary_page_linked():
    text = FILE.read_text(encoding="utf-8")
    missing = [m for m in release.marts() if f"{BLOB}docs/dictionary/{m}.md" not in text]
    assert missing == []


def test_states_the_schema_version_on_main():
    assert f"schema {release.schema_version()}" in FILE.read_text(encoding="utf-8")


def test_no_em_dashes():
    assert "\u2014" not in FILE.read_text(encoding="utf-8")
