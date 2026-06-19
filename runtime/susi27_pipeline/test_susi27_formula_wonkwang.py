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
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _subjects(regular_grade=1, career_achievement="A"):
    regular = [
        Subject(1, 1, "국어", "국어1", rank_grade=regular_grade),
        Subject(1, 2, "영어", "영어1", rank_grade=regular_grade),
        Subject(2, 1, "수학", "수학1", rank_grade=regular_grade),
        Subject(2, 2, "사회", "사회1", rank_grade=regular_grade),
        Subject(3, 1, "과학", "과학1", rank_grade=regular_grade),
    ]
    career = [
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement=career_achievement),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement=career_achievement),
        Subject(3, 1, "수학", "진로수학", rank_grade=None, achievement=career_achievement),
    ]
    return regular + career


def test_wonkwang_sports_science_full_score():
    result = calculate(_row(304), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 1000.0
    assert result.full_practical_total == 1600.0
    assert result.formula_key == "WONKWANG_2027_PRACTICAL_RECORD600_PRACTICAL1000"


def test_wonkwang_pe_education_full_score_and_csat_note():
    result = calculate(_row(308), _subjects(), {})
    assert result.status == "ready"
    assert result.full_practical_total == 1600.0
    assert any("수능최저" in item for item in result.evidence)


def test_wonkwang_record_formula_with_regular_and_career_average():
    result = calculate(_row(304), _subjects(regular_grade=3, career_achievement="B"), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 3.0
    assert result.record_score == 577.5
    assert result.full_practical_total == 1577.5


def test_wonkwang_attendance_uses_only_unexcused_absence_days():
    attendance = {"unexcused_absence_days": 7, "unexcused_late": 99}
    result = calculate(_row(304), _subjects(), attendance)
    assert result.status == "ready"
    assert result.record_score == 596.0
    assert result.full_practical_total == 1596.0


def test_wonkwang_practical_event_scores_by_department():
    sports = calculate(_row(304), _subjects(), {"practical_event_scores": [400, 280, 260]})
    education = calculate(_row(308), _subjects(), {"practical_event_scores": [500, 410]})
    assert sports.status == "ready"
    assert education.status == "ready"
    assert sports.practical_full_score == 940.0
    assert sports.full_practical_total == 1540.0
    assert education.practical_full_score == 910.0
    assert education.full_practical_total == 1510.0


def test_wonkwang_school_violence_deduction_and_ineligible():
    deducted = calculate(_row(304), _subjects(), {"school_violence_measure": 3})
    combined = calculate(_row(304), _subjects(), {"school_violence_measures": [3, 4]})
    ineligible = calculate(_row(304), _subjects(), {"school_violence_measure": 8})
    assert deducted.status == "ready"
    assert deducted.full_practical_total == 1580.0
    assert combined.status == "ready"
    assert combined.full_practical_total == 1540.0
    assert ineligible.status == "school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_wonkwang_current_raw_grade_ranges_match_official_formula():
    expected_ranges = {
        "1등급점수": "590",
        "2등급점수": "571.25~581.25",
        "3등급점수": "562.5~572.5",
        "4등급점수": "553.75~563.75",
        "5등급점수": "545~555",
        "6등급점수": "536.25~546.25",
        "7등급점수": "527.5~537.5",
        "8등급점수": "518.75~528.75",
        "9등급점수": "500",
    }
    for uid in [304, 308]:
        raw = _json(_row(uid), "raw_json")
        for key, value in expected_ranges.items():
            assert raw[key] == value


def test_wonkwang_current_subject_scope_excludes_other_subjects():
    for uid in [304, 308]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        assert raw["기타과목반영"] == "X"
        assert score_logic["subject_flags"]["기타"] == "X"
        assert score_logic["subject_flags"]["국어"] == "O"
        assert score_logic["subject_flags"]["영어"] == "O"
        assert score_logic["subject_flags"]["수학"] == "O"
        assert score_logic["subject_flags"]["사회"] == "O"
        assert score_logic["subject_flags"]["과학"] == "O"


def test_wonkwang_student_comprehensive_non_calculation():
    result = calculate(_row(314), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "WONKWANG_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_wonkwang_sports_science_full_score,
        test_wonkwang_pe_education_full_score_and_csat_note,
        test_wonkwang_record_formula_with_regular_and_career_average,
        test_wonkwang_attendance_uses_only_unexcused_absence_days,
        test_wonkwang_practical_event_scores_by_department,
        test_wonkwang_school_violence_deduction_and_ineligible,
        test_wonkwang_current_raw_grade_ranges_match_official_formula,
        test_wonkwang_current_subject_scope_excludes_other_subjects,
        test_wonkwang_student_comprehensive_non_calculation,
    ]:
        test()
    print("wonkwang_formula_tests_ok")
