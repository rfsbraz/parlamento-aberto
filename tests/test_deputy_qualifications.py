"""deputy_qualifications mart (#74).

Like test_initiative_events, PARLAMENTO_DATA_DIR points the data checks at a full data/ folder.
"""

import os
from pathlib import Path

import pytest

from parlamento_aberto.build import build
from parlamento_aberto.release import marts

FIXTURES = Path(__file__).parent / "fixtures" / "data"
DATA_DIR = Path(os.environ.get("PARLAMENTO_DATA_DIR", FIXTURES))
data_only = pytest.mark.skipif(DATA_DIR == FIXTURES, reason="needs the full data")

# One row per CadHabilitacoes entry in the fixtures, including the old XML shape.
FIXTURE_ROWS = [
    ("II", 4, 90011, "Curso sintético", "Curso sintético", 0, None),
    ("II", 5, 90012, None, None, 10, "C"),
    ("II", 5, 90013, "Secundário sintético ", "Secundário sintético", 12, "C"),
    ("XVII", 77, 90001, "Direito sintético ", "Direito sintético", 13, "C"),
    ("XVII", 77, 90002, "Mestrado sintético", "Mestrado sintético", 14, "F"),
    ("XVII", 321, 90003, "Pós-graduação sintética", "Pós-graduação sintética", 16, "C"),
]

# Entries and distinct people per biographical register, on the current data/.
EXPECTED_FULL = {
    "Constituinte": (22, 13),
    "I": (400, 249),
    "II": (34, 27),
    "III": (51, 38),
    "XVII": (422, 257),
}


@pytest.fixture(scope="module")
def con():
    return build(DATA_DIR)


def _rows(con):
    return con.sql(
        """
        select biography_legislature, cadastro_id, qualification_id,
            description_raw, description, type_code, status_code
        from deputy_qualifications
        order by biography_legislature, cadastro_id, qualification_id
        """
    ).fetchall()


def test_mart_is_published():
    assert "deputy_qualifications" in marts()


def test_fixture_rows_match_cad_habilitacoes(con):
    if DATA_DIR != FIXTURES:
        pytest.skip("fixture content only")
    assert _rows(con) == FIXTURE_ROWS


def test_description_keeps_the_source_text_and_a_trimmed_form(con):
    if DATA_DIR != FIXTURES:
        pytest.skip("fixture content only")
    rows = {(r[0], r[2]): r for r in _rows(con)}
    raw, trimmed = rows[("XVII", 90001)][3], rows[("XVII", 90001)][4]
    assert raw == "Direito sintético "
    assert trimmed == "Direito sintético"
    assert raw != trimmed
    raw, trimmed = rows[("II", 90013)][3], rows[("II", 90013)][4]
    assert raw.endswith(" ")
    assert trimmed == raw.strip()


def test_codes_are_the_published_values_without_invented_labels(con):
    cols = [c[0] for c in con.sql("describe deputy_qualifications").fetchall()]
    assert "type_code" in cols and "status_code" in cols
    assert "type_label" not in cols and "status_label" not in cols
    assert "type_name" not in cols and "status_name" not in cols
    codes = con.sql(
        "select distinct type_code, status_code from deputy_qualifications order by 1, 2"
    ).fetchall()
    if DATA_DIR == FIXTURES:
        assert codes == [
            (0, None),
            (10, "C"),
            (12, "C"),
            (13, "C"),
            (14, "F"),
            (16, "C"),
        ]


def test_qualification_id_is_unique_per_register(con):
    (dupes,) = con.sql(
        """
        select count(*) from (
            select 1 from deputy_qualifications
            group by biography_legislature, qualification_id
            having count(*) > 1
        )
        """
    ).fetchone()
    assert dupes == 0


def test_every_row_has_cadastro_and_qualification_id(con):
    (n,) = con.sql(
        """
        select count(*) from deputy_qualifications
        where cadastro_id is null or qualification_id is null
           or biography_legislature is null
        """
    ).fetchone()
    assert n == 0


def test_a_register_without_entries_has_no_row(con):
    if DATA_DIR != FIXTURES:
        pytest.skip("fixture content only")
    ids = [r[1] for r in _rows(con) if r[0] == "XVII"]
    assert 162 not in ids
    assert 416 not in ids


@data_only
def test_counts_per_biography_legislature_are_pinned(con):
    got = {
        legislature: (n, people)
        for legislature, n, people in con.sql(
            """
            select biography_legislature, count(*), count(distinct cadastro_id)
            from deputy_qualifications
            group by 1
            """
        ).fetchall()
    }
    assert got == EXPECTED_FULL
