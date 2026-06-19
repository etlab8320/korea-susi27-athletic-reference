import hashlib
import json
import sqlite3
from pathlib import Path


CANONICAL_PDF = "source_files/pdfs_official/충남대학교/2027_충남대학교_수시모집요강.pdf"
CANONICAL_TEXT = (
    "/Users/etlab/.miho/discord/guilds/1507988396235296778/channels/"
    "10___1508422955460198420/threads/thread__1513557600497565696/work/"
    "susi27_pipeline/texts/pdfs_official__충남대학교__2027_충남대학교_수시모집요강.txt"
)
OFFICIAL_PDF_SHA256 = "8fa06687ba847d0c159b81532674996615988ba1253c30c643501284fe350c20"


def _row(uid=370):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json, c.department_rename_json,
                   c.school_info_json, c.normalization_status_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_chungnam_canonical_source_pdf_matches_official_refetch():
    assert _sha256(CANONICAL_PDF) == OFFICIAL_PDF_SHA256
    row = _row()
    assert row["source_status"] == "official_pdf_codex_verified"
    assert row["pdf_rel_path"] == CANONICAL_PDF
    assert row["text_path"] == CANONICAL_TEXT


def test_chungnam_sports_science_track_uses_2027_official_name_everywhere():
    row = _row()
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    rename = _json(row, "department_rename_json")
    school_info = _json(row, "school_info_json")

    expected = "학생부종합Ⅰ(면접전형)"
    assert row["department"] == "스포츠과학과"
    assert row["admission_track"] == expected
    assert raw["전형명"] == expected
    assert score_logic["admission_track_name"] == expected
    assert rename["admission_track_2027"] == expected
    assert school_info["admission_track_current"] == expected
    assert rename["admission_track_original"] == "종합Ⅰ일반"


if __name__ == "__main__":
    test_chungnam_canonical_source_pdf_matches_official_refetch()
    test_chungnam_sports_science_track_uses_2027_official_name_everywhere()
    print("chungnam_formula_tests_ok")
