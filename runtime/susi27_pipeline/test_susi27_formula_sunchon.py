from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='256'
    """
    return dict(con.execute(query).fetchone())


def _subjects(grade=1):
    return [
        Subject(1, 1, "국어", "국어", 3, grade),
        Subject(1, 1, "영어", "영어", 3, grade),
        Subject(1, 1, "수학", "수학", 3, grade),
        Subject(1, 1, "사회", "사회", 3, grade),
        Subject(1, 1, "과학", "과학", 3, grade),
    ]


def test_sunchon_full_score_default_practical_caps_record():
    result = calculate(_row(), _subjects(1), {})
    assert result.status == "ready"
    assert result.record_score == 250.0
    assert result.practical_full_score == 750.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SUNCHON_2027_PRACTICAL_RECORD250_PRACTICAL750"


def test_sunchon_official_example_average_and_career_bonus():
    subjects = [
        Subject(1, 1, "국어", "국어", 4, 1),
        Subject(1, 2, "국어", "국어", 4, 2),
        Subject(1, 1, "영어", "영어I", 4, 2),
        Subject(1, 2, "영어", "영어II", 4, 2),
        Subject(1, 1, "수학", "수학I", 4, 2),
        Subject(1, 2, "수학", "수학II", 4, 2),
        Subject(2, 1, "국어", "화법과작문", 2, 1),
        Subject(2, 2, "국어", "화법과작문", 2, 2),
        Subject(2, 1, "영어", "영어회화", 4, 2),
        Subject(2, 2, "영어", "영어회화", 4, 1),
        Subject(2, 1, "수학", "수학I", 4, 2),
        Subject(2, 2, "수학", "수학I", 4, 3),
        Subject(2, 1, "사회", "한국지리", 4, 4),
        Subject(2, 2, "사회", "한국지리", 4, 3),
        Subject(2, 1, "사회", "윤리와사상", 2, 2),
        Subject(2, 2, "사회", "윤리와사상", 2, 2),
        Subject(3, 1, "국어", "문학", 4, 2),
        Subject(3, 1, "사회", "정치와법", 2, 1),
        Subject(1, 1, "사회", "여행지리", 2, None, "A"),
        Subject(2, 2, "국어", "실용국어", 2, None, "B"),
        Subject(3, 1, "영어", "실용영어", 4, None, "B"),
        Subject(3, 1, "수학", "실용수학", 2, None, "C"),
    ]
    result = calculate(_row(), subjects, {"practical_score": 500})
    assert result.status == "ready"
    assert result.reflected_average_grade == 2.064516
    assert result.record_score == 217.83
    assert result.full_practical_total == 717.83


def test_sunchon_default_excludes_third_grade_second_semester():
    subjects = _subjects(1)
    subjects.append(Subject(3, 2, "국어", "3-2국어", 30, 9))
    result = calculate(_row(), subjects, {"practical_score": 100})
    assert result.reflected_average_grade == 1.0
    assert result.record_score == 250.0
    assert result.full_practical_total == 350.0


def test_sunchon_school_violence_uses_highest_deduction_only():
    result = calculate(_row(), _subjects(1), {"school_violence_measures": [1, 4, 8]})
    assert result.status == "ready"
    assert result.full_practical_total == 800.0


def test_sunchon_practical_absent_is_ineligible():
    result = calculate(_row(), _subjects(1), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


def test_sunchon_current_db_matches_official_minimum_csat():
    row = _row()
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    admission_meta = json.loads(row["admission_meta_json"])
    eligibility = json.loads(row["eligibility_json"])

    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


if __name__ == "__main__":
    for test in [
        test_sunchon_full_score_default_practical_caps_record,
        test_sunchon_official_example_average_and_career_bonus,
        test_sunchon_default_excludes_third_grade_second_semester,
        test_sunchon_school_violence_uses_highest_deduction_only,
        test_sunchon_practical_absent_is_ineligible,
        test_sunchon_current_db_matches_official_minimum_csat,
    ]:
        test()
    print("sunchon_formula_tests_ok")
