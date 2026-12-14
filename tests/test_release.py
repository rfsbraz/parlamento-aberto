"""Data release (#9): assets, manifest, drift check and tag, on the fixtures."""

import csv
import gzip
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

import duckdb
import pytest

from parlamento_aberto import release
from parlamento_aberto.build import MODELS, load_schema

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "data"
SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("release")
    changelog = out.parent / "data-changelog.md"
    changelog.write_text("# Data changelog\n\n## Unreleased\n\n- schema: first release.\n")
    code = release.main(
        [
            "build",
            "--data", str(FIXTURES),
            "--out", str(out),
            "--sha", SHA,
            "--date", "2026-10-20",
            "--changelog", str(changelog),
            "--tags", "",
        ]
    )  # fmt: skip
    assert code == 0
    return out


def test_one_parquet_and_one_csv_per_mart(built):
    marts = release.marts()
    on_disk = sorted(p.name for p in (MODELS / "marts").glob("*.sql"))
    assert sorted(f"{m}.sql" for m in marts) == on_disk
    names = sorted(p.name for p in built.iterdir())
    expected = sorted(
        [f"{m}.parquet" for m in marts]
        + [f"{m}.csv.gz" for m in marts]
        + ["manifest.json", "CHANGELOG.md"]
    )
    assert names == expected


def test_parquet_matches_the_built_mart(built):
    manifest = json.loads((built / "manifest.json").read_text())
    for mart in release.marts():
        (n,) = duckdb.sql(f"select count(*) from '{built / (mart + '.parquet')}'").fetchone()
        assert n == manifest["marts"][mart]["rows"], mart


def test_csv_has_the_attribution_header_and_every_row(built):
    manifest = json.loads((built / "manifest.json").read_text())
    for mart in release.marts():
        with gzip.open(built / f"{mart}.csv.gz", "rt", encoding="utf-8") as f:
            first = f.readline()
            body = f.read()
        election = release.election_source(mart)
        source = (
            f"# {election[0]}, descarregados a "
            if election
            else "# Fonte: Assembleia da República, dados abertos, atualizados a "
        )
        assert first.startswith(source), mart
        assert manifest["marts"][mart]["attribution"] in first, mart
        assert release.mart_licence(mart) in first and SHA in first
        rows = list(csv.reader(io.StringIO(body)))
        assert rows[0] == [c for c in load_schema()[mart]["columns"]], mart
        assert len(rows) - 1 == manifest["marts"][mart]["rows"], mart


def test_manifest(built):
    m = json.loads((built / "manifest.json").read_text())
    assert m["schema_version"] == release.schema_version()
    assert m["schema_version"].split(".")[0].isdigit()
    assert m["data_commit"] == SHA
    assert m["tag"] == "data-2026-10-20"
    assert m["built_at"].endswith("Z")
    assert m["attribution"] == "Fonte: Assembleia da República, dados abertos"
    assert m["licence"]["marts"] == "CC BY 4.0"  # the full split is in test_licence.py
    # Row counts per mart and per legislature for marts that have one.
    deputies = m["marts"]["deputies"]
    assert deputies["rows"] > 0 and deputies["rows_by_legislature"] is None
    votes = m["marts"]["votes"]
    assert sum(votes["rows_by_legislature"].values()) == votes["rows"]
    # Every file is listed with its SHA-256.
    for mart, entry in m["marts"].items():
        for kind in ("parquet", "csv"):
            f = entry["files"][kind]
            digest = hashlib.sha256((built / f["name"]).read_bytes()).hexdigest()
            assert f["sha256"] == digest, (mart, kind)
    # Every source in the lock, with its hash (null where the fixture lock leaves it out)
    # and fetch date.
    lock = json.loads((FIXTURES / "_meta" / "sources.lock.json").read_text())
    assert sorted(m["sources"]) == sorted(lock)
    for key, entry in m["sources"].items():
        assert entry == {"sha256": lock[key].get("sha256"), "fetched": lock[key]["fetched"]}


def test_changelog_excerpt(built):
    text = (built / "CHANGELOG.md").read_text()
    assert text.startswith("# data-2026-10-20")
    assert "- schema: first release." in text
    assert "## Unreleased" not in text


def manifest_with(counts):
    return {
        "marts": {m: {"rows": sum(c.values()), "rows_by_legislature": c} for m, c in counts.items()}
    }


def test_drift_blocks_a_drop_over_five_percent():
    prev = manifest_with({"votes": {"XVI": 1000, "XVII": 100}})
    assert release.drift(prev, manifest_with({"votes": {"XVI": 950, "XVII": 100}}), set()) == []
    assert release.drift(prev, manifest_with({"votes": {"XVI": 949, "XVII": 100}}), set()) == [
        "votes XVI: 1000 -> 949 (-5.1%)"
    ]
    # A legislature or a mart that disappears is a drop to zero.
    assert release.drift(prev, manifest_with({"votes": {"XVI": 1000}}), set()) == [
        "votes XVII: 100 -> 0 (-100.0%)"
    ]
    assert release.drift(prev, manifest_with({}), set()) == [
        "votes XVI: 1000 -> 0 (-100.0%)",
        "votes XVII: 100 -> 0 (-100.0%)",
    ]
    # Growth and new marts never block.
    assert (
        release.drift(prev, manifest_with({"votes": {"XVI": 2000, "XVII": 100}, "x": {}}), set())
        == []
    )


def test_drift_allows_shrinkage_on_a_rolling_mart():
    # agenda is a moving window: 36 to 34 is a normal expiry, not a broken release.
    prev = manifest_with({"agenda": {"XVII": 36}, "votes": {"XVII": 100}})
    assert (
        release.drift(prev, manifest_with({"agenda": {"XVII": 34}, "votes": {"XVII": 100}}), set())
        == []
    )
    # A legislature change is not an empty mart: the window just moved.
    assert (
        release.drift(prev, manifest_with({"agenda": {"XVIII": 12}, "votes": {"XVII": 100}}), set())
        == []
    )
    # A drop to zero still blocks, and so does shrinkage on a historical mart.
    assert release.drift(
        prev, manifest_with({"agenda": {"XVII": 0}, "votes": {"XVII": 100}}), set()
    ) == ["agenda all: 36 -> 0 (-100.0%)"]
    assert release.drift(
        prev, manifest_with({"agenda": {"XVII": 34}, "votes": {"XVII": 90}}), set()
    ) == ["votes XVII: 100 -> 90 (-10.0%)"]


def test_drift_on_marts_without_legislature():
    prev = {"marts": {"deputies": {"rows": 100, "rows_by_legislature": None}}}
    new = {"marts": {"deputies": {"rows": 90, "rows_by_legislature": None}}}
    assert release.drift(prev, new, set()) == ["deputies all: 100 -> 90 (-10.0%)"]
    assert release.drift(prev, new, {("deputies", "all")}) == []


def test_acknowledgements_must_be_new():
    excerpt = "- drift: votes XVI: AR removed duplicated votes.\n- drift: deputies all: x\n"
    previous = "- drift: deputies all: x\n"
    assert release.acknowledgements(excerpt, previous) == {("votes", "XVI")}
    assert release.acknowledgements(excerpt, None) == {("votes", "XVI"), ("deputies", "all")}


def test_unacknowledged_drift_produces_no_release(built, tmp_path):
    prev = json.loads((built / "manifest.json").read_text())
    prev["marts"]["votes"]["rows_by_legislature"]["XVII"] *= 2
    (tmp_path / "manifest.json").write_text(json.dumps(prev))
    (tmp_path / "CHANGELOG.md").write_text("# data-2026-10-19\n")
    changelog = tmp_path / "data-changelog.md"
    changelog.write_text("## Unreleased\n\n")
    out = tmp_path / "out"
    args = [
        "build", "--data", str(FIXTURES), "--out", str(out), "--sha", SHA,
        "--date", "2026-10-20", "--changelog", str(changelog), "--tags", "data-2026-10-19",
        "--previous", str(tmp_path),
    ]  # fmt: skip
    assert release.main(args) == 1
    assert not out.exists() or not any(out.iterdir())
    # Acknowledged in the changelog, it goes through.
    changelog.write_text("## Unreleased\n\n- drift: votes XVII: test.\n")
    assert release.main(args) == 0
    assert (out / "manifest.json").exists()


# Source row drops against the previous release's lock. Replays 2026-10-26: the release
# data-2026-10-26 had 7984 XVII interventions in the lock, main now has 149.

PREVIOUS_LOCK = {
    "intervencoes/XVII": {"records": 7984},
    "iniciativas/XVII": {"records": 2346},
    "agenda_parlamentar/XVII": {"records": 75},
}
LOCK_NOW = {
    "intervencoes/XVII": {"records": 149},
    "iniciativas/XVII": {"records": 2353},
    "agenda_parlamentar/XVII": {"records": 50},
}


def test_source_drops_over_five_percent_in_core_datasets():
    assert release.source_drops(PREVIOUS_LOCK, LOCK_NOW, set()) == [
        "intervencoes XVII: 7984 -> 149 (-98.1%)"
    ]
    assert release.source_drops(PREVIOUS_LOCK, LOCK_NOW, {("intervencoes", "XVII")}) == []
    assert release.source_drops(PREVIOUS_LOCK, PREVIOUS_LOCK, set()) == []
    assert release.source_drops({}, LOCK_NOW, set()) == []


def test_source_drops_cli_blocks_until_acknowledged(tmp_path, capsys):
    previous = tmp_path / "previous"
    previous.mkdir()
    (previous / "sources.lock.json").write_text(json.dumps(PREVIOUS_LOCK))
    (previous / "CHANGELOG.md").write_text("# data-2026-10-26\n\nNo schema changes.\n")
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps(LOCK_NOW))
    changelog = tmp_path / "changelog.md"
    changelog.write_text("## Unreleased\n\n- schema: x.\n")
    args = ["source-drops", "--lock", str(lock), "--previous", str(previous)]
    args += ["--changelog", str(changelog)]
    assert release.main(args) == 1
    err = capsys.readouterr().err
    assert "intervencoes XVII: 7984 -> 149 (-98.1%)" in err
    assert "do not move a test pin" in err
    changelog.write_text("## Unreleased\n\n- drift: intervencoes XVII: AR cut the file.\n")
    assert release.main(args) == 0
    # A note the previous release already carried does not count again.
    (previous / "CHANGELOG.md").write_text("- drift: intervencoes XVII: AR cut the file.\n")
    assert release.main(args) == 1
    # No previous release, nothing to compare.
    (previous / "sources.lock.json").unlink()
    assert release.main(args) == 0


def test_next_tag():
    assert release.next_tag("2026-10-20", []) == "data-2026-10-20"
    assert release.next_tag("2026-10-20", ["data-2026-10-19"]) == "data-2026-10-20"
    assert release.next_tag("2026-10-20", ["data-2026-10-20"]) == "data-2026-10-20-2"
    assert release.next_tag("2026-10-20", ["data-2026-10-20", "data-2026-10-20-2"]) == (
        "data-2026-10-20-3"
    )


def test_failing_data_tests_block_publishing():
    # The workflow runs the data tests before building, and publishes only after the build.
    text = (Path(__file__).parents[1] / ".github" / "workflows" / "data-release.yml").read_text()
    steps = [line.strip() for line in text.splitlines() if line.strip().startswith("- name:")]
    names = [s.removeprefix("- name:").strip() for s in steps]
    assert names.index("Data tests") < names.index("Build release") < names.index("Publish")


def test_source_row_drops_are_checked_before_the_data_tests():
    # A partial AR file first fails the pins in the data tests, whose fix is not to move
    # them, so the release says it is a row drop before running them.
    text = (Path(__file__).parents[1] / ".github" / "workflows" / "data-release.yml").read_text()
    steps = [line.strip() for line in text.splitlines() if line.strip().startswith("- name:")]
    names = [s.removeprefix("- name:").strip() for s in steps]
    assert names.index("Previous release") < names.index("Source row drops")
    assert names.index("Source row drops") < names.index("Data tests")


def test_no_data_means_no_release(tmp_path):
    shutil.copytree(FIXTURES, tmp_path / "data")
    (tmp_path / "data" / "_meta" / "sources.lock.json").unlink()
    with pytest.raises(SystemExit):
        release.main(["build", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "o"),
                      "--sha", SHA, "--date", "2026-10-20", "--tags", ""])  # fmt: skip


def test_changelog_ends_on_the_current_schema_version():
    """The newest schema line in the changelog names schema_version, so two PRs cannot share one."""
    text = (ROOT / "docs" / "data-changelog.md").read_text(encoding="utf-8")
    tagged = [
        re.search(r"\(schema (\d+\.\d+\.\d+)", line)
        for line in text.splitlines()
        if line.startswith("- schema:")
    ]
    latest = [m.group(1) for m in tagged if m][-1]
    assert latest == release.schema_version()
