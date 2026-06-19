from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/목포대학교/2027_목포대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__목포대학교__2027_목포대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "f931be011067f1751d28044cb528a9bca8597f2ce63c4bbc0bc1e9850ae70400"
OFFICIAL_TEXT_SHA256 = "d9920bd93eaa9271cf9e2ca27c5cd18666fb42ef4c4ec752bcd562bf752e4593"
SOURCE_ROWS = [185, 186, 187, 190]
EXPECTED_FORMULA_KEYS = {
    "185": "MOKPO_2027_COURSE900_ATT100_CAREER_ADD5",
    "186": "MOKPO_2027_NO_RECRUIT_OR_HOLISTIC",
    "187": "MOKPO_2027_NO_RECRUIT_OR_HOLISTIC",
    "190": "MOKPO_2027_COURSE900_ATT100_CAREER_ADD5",
}


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, q.status q_status, q.reason q_reason,
                   c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.school_info_json,
                   c.admission_meta_json, c.eligibility_json
              from db_university_rows d
              left join rule_extraction_queue q using(university_id)
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects(rank_grade=1, achievement="A"):
    return [
        Subject(1, 1, "국어", "국어", 3, rank_grade),
        Subject(1, 1, "영어", "영어", 3, rank_grade),
        Subject(1, 1, "수학", "수학", 3, rank_grade),
        Subject(1, 1, "사회", "통합사회", 3, rank_grade),
        Subject(3, 1, "국어", "진로국어", 1, None, achievement),
        Subject(3, 1, "영어", "진로영어", 1, None, achievement),
        Subject(3, 1, "사회", "사회문제탐구", 1, None, achievement),
    ]


def test_mokpo_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_mokpo_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        school_info = _json(_row(uid), "school_info_json")
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_mokpo_formula_keys_and_minimum_csat_are_normalized():
    for uid, formula_key in EXPECTED_FORMULA_KEYS.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_mokpo_current_match_rows_keep_record_attendance_and_career_split():
    for uid, quota in [(185, "8"), (190, "5")]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        result = calculate(row, _subjects(), {"unexcused_absence_days": 0})

        assert row["quota"] == quota
        assert row["source_status"] == "official_pdf_codex_verified"
        assert raw["정원"] == quota
        assert raw["내신교과"] == "90"
        assert raw["내신출결"] == "10"
        assert raw["내신기타"] == ""
        assert score_logic["record_components"]["course_score_full"] == "900"
        assert score_logic["record_components"]["attendance_full_score"] == "100"
        assert score_logic["record_components"]["career_additive_max"] == "5"
        assert result.status == "ready"
        assert result.record_full_score == 1005.0
        assert result.record_score == 1005.0


def test_mokpo_student_comprehensive_regional_no_recruitment_is_blocked():
    row = _row(187)
    raw = _json(row, "raw_json")
    result = calculate(row, _subjects(), {"unexcused_absence_days": 0})

    assert row["quota"] == "0"
    assert row["q_status"] == "non_calculation_track"
    assert raw["정원"] == "0"
    assert result.status == "non_calculation_track"
    assert result.formula_key == "MOKPO_2027_NO_RECRUIT_OR_HOLISTIC"
    assert result.full_practical_total is None


def test_mokpo_student_comprehensive_general_is_holistic_noncalc():
    row = _row(186)
    result = calculate(row, _subjects(), {"unexcused_absence_days": 0})

    assert row["admission_track"] == "종합일반"
    assert result.status == "non_calculation_track"
    assert result.formula_key == "MOKPO_2027_NO_RECRUIT_OR_HOLISTIC"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_mokpo_official_source_hashes_are_locked,
        test_mokpo_db_rows_are_locked_to_official_source_hashes,
        test_mokpo_current_match_rows_keep_record_attendance_and_career_split,
        test_mokpo_student_comprehensive_regional_no_recruitment_is_blocked,
    ]:
        test()
    print("mokpo_formula_tests_ok")
