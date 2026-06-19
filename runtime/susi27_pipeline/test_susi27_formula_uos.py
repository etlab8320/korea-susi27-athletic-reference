import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

OFFICIAL_PDF_SHA256 = "f9e46d6ba906f235a632f5bba09f535c6a4b06ee933e67281b25ad30574b0529"
OFFICIAL_TEXT_SHA256 = "f6ef68a64f22451529deb6665bd690b9f04aef9858025af26ebfb00c8c61950a"
FORMULA_KEY = "UOS_2027_STUDENT_COMPREHENSIVE_INTERVIEW_NON_CALCULATION"


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.score_logic_json, c.admission_meta_json, c.eligibility_json, c.practical_events_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id='233'
    """
    return dict(con.execute(query).fetchone())


def _json(value):
    return json.loads(value)


def test_uos_official_source_hashes_are_locked():
    assert _sha256("source_files/pdfs_official/서울시립대학교/2027_서울시립대학교_수시모집요강.pdf") == OFFICIAL_PDF_SHA256
    assert _sha256("texts/pdfs_official__서울시립대학교__2027_서울시립대학교_수시모집요강.txt") == OFFICIAL_TEXT_SHA256


def test_uos_student_comprehensive_row_is_non_calculation_with_no_minimum_csat():
    row = _row()
    raw = _json(row["raw_json"])
    score = _json(row["score_logic_json"])
    admission = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    practical = _json(row["practical_events_json"])

    assert row["university"] == "서울시립대학교"
    assert row["department"] == "스포츠과학과"
    assert row["admission_track"] == "학생부종합"
    assert row["quota"] == "8"
    assert raw["1단계학생부"] == "100"
    assert raw["1단계배수"] == "3"
    assert raw["2단계기타"] == "50"
    assert raw["2단계면접"] == "50"
    assert score["formula_key"] == FORMULA_KEY
    assert score["calculation_readiness"] == "non_calculation_track_with_clear_reason"

    for payload in (
        raw["minimum_csat"],
        score["minimum_csat"],
        admission["minimum_csat"],
        eligibility["minimum_csat"],
    ):
        assert payload["has_minimum"] is False
        assert payload["detail"] == "없음"

    assert practical["no_practical"] is True
    result = calculate(row, [], {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == FORMULA_KEY


if __name__ == "__main__":
    test_uos_official_source_hashes_are_locked()
    test_uos_student_comprehensive_row_is_non_calculation_with_no_minimum_csat()
    print("uos_formula_tests_ok")
