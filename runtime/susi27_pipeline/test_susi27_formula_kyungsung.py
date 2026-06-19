from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "b80045807df5f1e6b89b33d927f319bb3dfceb15dfe0d5740cd3c885aa87ec1c"
OFFICIAL_TEXT_SHA = "0dd0c81f7bb74557ee471c0adcb7f24d8ff1958e5959303cc2eca7ba2efbe510"
KYUNGSUNG_SOURCE_ROWS = ("38", "39")


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid="38"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.eligibility_json,
               c.calculation_test_json,
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (uid,)).fetchone())


def _subjects(rank_grade=1):
    subjects = []
    for category in ["국어", "수학", "영어", "사회", "기타"]:
        for index in range(2):
            subjects.append(Subject(1, index + 1, category, f"{category}{index}", rank_grade=rank_grade))
    return subjects


def test_kyungsung_official_source_hashes_are_locked():
    from hashlib import sha256
    from pathlib import Path

    assert sha256(Path("source_files/pdfs_official/경성대학교/2027_경성대학교_수시모집요강.pdf").read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert sha256(Path("verify_27_audit/fetched_pdfs/경성대학교.pdf").read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert sha256(Path("texts/pdfs_official__경성대학교__2027_경성대학교_수시모집요강.txt").read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA


def test_kyungsung_db_rows_are_locked_to_official_source_hashes():
    for uid in KYUNGSUNG_SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = json.loads(row[key])
            assert payload["official_pdf_sha256"] == OFFICIAL_PDF_SHA
            assert payload["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_kyungsung_practical_track_full_score():
    score_logic = json.loads(_row("38")["score_logic_json"])
    assert score_logic["formula_key"] == "KYUNGSUNG_2027_OFFICIAL_SPORTS_HEALTH_RECORD100_PRACTICAL900"
    assert score_logic["minimum_csat"] == {"detail": "없음", "has_minimum": "X"}

    result = calculate(_row("38"), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 100.0
    assert result.record_full_score == 100.0
    assert result.practical_full_score == 900.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "KYUNGSUNG_2027_OFFICIAL_SPORTS_HEALTH_RECORD100_PRACTICAL900"


def test_kyungsung_grade2_record_uses_official_point_table():
    result = calculate(_row("38"), _subjects(rank_grade=2), {})
    assert result.status == "ready"
    assert result.record_score == 98.0
    assert result.full_practical_total == 998.0


def test_kyungsung_practical_event_scores_convert_by_4_5():
    result = calculate(_row("38"), _subjects(), {"practical_event_scores": [100, 98]})
    assert result.status == "ready"
    assert result.full_practical_total == 991.0


def test_kyungsung_school_violence_highest_measure_rule():
    result = calculate(_row("38"), _subjects(), {"school_violence_measures": [2, 4]})
    assert result.status == "ready"
    assert result.full_practical_total == 950.0


def test_kyungsung_ineligible_cases():
    violence = calculate(_row("38"), _subjects(), {"school_violence_measure": 8})
    absent = calculate(_row("38"), _subjects(), {"practical_absent": True})
    assert violence.status == "kyungsung_school_violence_ineligible"
    assert absent.status == "kyungsung_practical_absent_ineligible"


def test_kyungsung_student_record_comprehensive_is_non_calculation():
    row = _row("39")
    raw = json.loads(row["raw_json"])
    eligibility = json.loads(row["eligibility_json"])
    score_logic = json.loads(row["score_logic_json"])

    assert raw["검정고시"] == "X"
    assert raw["특성화고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["specialized_vocational_high_school"] == "X"
    assert eligibility["normalized"]["검정고시"] is False
    assert eligibility["normalized"]["특성화고"] is False
    assert score_logic["calculation_readiness"] == "non_calculation_track"
    assert score_logic["formula_key"] == "KYUNGSUNG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"
    assert score_logic["minimum_csat"] == {"detail": "없음", "has_minimum": "X"}
    assert score_logic["official_2027_formula"]["formula_key"] == (
        "KYUNGSUNG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"
    )

    result = calculate(_row("39"), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "KYUNGSUNG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_kyungsung_official_source_hashes_are_locked,
        test_kyungsung_db_rows_are_locked_to_official_source_hashes,
        test_kyungsung_practical_track_full_score,
        test_kyungsung_grade2_record_uses_official_point_table,
        test_kyungsung_practical_event_scores_convert_by_4_5,
        test_kyungsung_school_violence_highest_measure_rule,
        test_kyungsung_ineligible_cases,
        test_kyungsung_student_record_comprehensive_is_non_calculation,
    ]:
        test()
    print("kyungsung_formula_tests_ok")
