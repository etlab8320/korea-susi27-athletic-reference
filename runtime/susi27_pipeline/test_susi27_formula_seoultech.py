import hashlib
import json
import sqlite3
from pathlib import Path

from susi27_university_formula_plugins import calculate


CANONICAL_PDF = "source_files/pdfs_official/서울과학기술대학교/2027_서울과학기술대학교_수시모집요강.pdf"
CANONICAL_TEXT = (
    "/Users/etlab/.miho/discord/guilds/1507988396235296778/channels/"
    "10___1508422955460198420/threads/thread__1513557600497565696/work/"
    "susi27_pipeline/texts/pdfs_official__서울과학기술대학교__2027_서울과학기술대학교_수시모집요강.txt"
)
OFFICIAL_PDF_SHA256 = "e64c10feacc94e5f5eb8d1fc85263a898a6bf84ac3aab37a9a0b5239e83017f0"


def _row(uid):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json, c.eligibility_json, c.admission_meta_json,
                   c.normalization_status_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_seoultech_canonical_source_pdf_matches_official_refetch():
    assert _sha256(CANONICAL_PDF) == OFFICIAL_PDF_SHA256
    for uid in [228, 229]:
        row = _row(uid)
        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["pdf_rel_path"] == CANONICAL_PDF
        assert row["text_path"] == CANONICAL_TEXT


def test_seoultech_rural_sports_science_disallows_qualification_exam():
    row = _row(228)
    raw = _json(row, "raw_json")
    eligibility = _json(row, "eligibility_json")

    assert row["department"] == "스포츠과학과"
    assert row["admission_track"] == "농어촌학생"
    assert row["quota"] == "3"
    assert raw["정원"] == "3"
    assert raw["검정고시"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["normalized"]["검정고시"] is False


def test_seoultech_school_record_excellence_quota_matches_official_pdf():
    row = _row(229)
    raw = _json(row, "raw_json")
    admission_meta = _json(row, "admission_meta_json")

    assert row["department"] == "스포츠과학과"
    assert row["admission_track"] == "학교생활우수자"
    assert row["quota"] == "15"
    assert raw["정원"] == "15"
    assert admission_meta["quota"] == "15"


def test_seoultech_student_comprehensive_tracks_are_non_calculation():
    for uid in (228, 229):
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")
        result = calculate(row, [], {})

        assert score_logic["formula_key"] == "SEOULTECH_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert result.status == "non_calculation_track"
        assert result.formula_key == "SEOULTECH_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    test_seoultech_canonical_source_pdf_matches_official_refetch()
    test_seoultech_rural_sports_science_disallows_qualification_exam()
    test_seoultech_school_record_excellence_quota_matches_official_pdf()
    test_seoultech_student_comprehensive_tracks_are_non_calculation()
    print("seoultech_formula_tests_ok")
