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
    credit: float = 5.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.admission_meta_json, c.eligibility_json,
               c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    subjects = [
        Subject(1, 1, "국어", "국어"),
        Subject(1, 2, "영어", "영어"),
        Subject(2, 1, "수학", "수학"),
        Subject(2, 2, "사회", "사회"),
        Subject(3, 1, "과학", "과학"),
        Subject(1, 1, "한국사", "한국사"),
        Subject(1, 2, "국어", "독서"),
        Subject(2, 1, "영어", "영어I"),
        Subject(2, 2, "수학", "수학I"),
        Subject(3, 1, "사회", "사회문화"),
        Subject(2, 1, "과학", "물리학I"),
        Subject(3, 1, "과학", "화학I"),
        Subject(2, 1, "국어", "심화국어", 5, None, "A"),
        Subject(2, 2, "영어", "영어권문화", 5, None, "A"),
        Subject(3, 1, "수학", "수학과제탐구", 5, None, "A"),
    ]
    return subjects


def test_pknu_practical_track_uses_stage1_40_and_practical_60():
    result = calculate(_row(199), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "PKNU_2027_OFFICIAL_RECORD_ATTENDANCE_PRACTICAL"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0


def test_pknu_course_tracks_use_course900_attendance100():
    result = calculate(_row(201), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_pknu_db_formula_key_and_minimum_csat_are_normalized():
    practical = _row(199)
    course = _row(201)
    rural = _row(205)
    future = _row(207)
    social = _row(208)

    for row in (practical, course, rural):
        score_logic = json.loads(row["score_logic_json"])
        assert score_logic["formula_key"] == "PKNU_2027_OFFICIAL_RECORD_ATTENDANCE_PRACTICAL"
    assert json.loads(future["score_logic_json"])["formula_key"] == "PKNU_2027_OFFICIAL_RECORD_ATTENDANCE_PRACTICAL"
    assert json.loads(social["score_logic_json"])["formula_key"] == "PKNU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"

    practical_score_logic = json.loads(practical["score_logic_json"])
    course_score_logic = json.loads(course["score_logic_json"])
    rural_score_logic = json.loads(rural["score_logic_json"])
    future_score_logic = json.loads(future["score_logic_json"])
    social_score_logic = json.loads(social["score_logic_json"])
    practical_meta = json.loads(practical["admission_meta_json"])
    course_meta = json.loads(course["admission_meta_json"])
    rural_meta = json.loads(rural["admission_meta_json"])
    future_meta = json.loads(future["admission_meta_json"])
    social_meta = json.loads(social["admission_meta_json"])
    practical_eligibility = json.loads(practical["eligibility_json"])
    course_eligibility = json.loads(course["eligibility_json"])
    rural_eligibility = json.loads(rural["eligibility_json"])
    future_eligibility = json.loads(future["eligibility_json"])
    social_eligibility = json.loads(social["eligibility_json"])
    practical_raw = json.loads(practical["raw_json"])
    course_raw = json.loads(course["raw_json"])
    rural_raw = json.loads(rural["raw_json"])
    future_raw = json.loads(future["raw_json"])
    social_raw = json.loads(social["raw_json"])

    assert practical_score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert course_score_logic["minimum_csat"] == {"has_minimum": True, "detail": "2합 8"}
    assert rural_score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert future_score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert social_score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert practical_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert course_meta["minimum_csat"] == {"has_minimum": True, "detail": "2합 8"}
    assert rural_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert future_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert social_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert practical_eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert course_eligibility["minimum_csat"] == {"has_minimum": True, "detail": "2합 8"}
    assert rural_eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert future_eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert social_eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert practical_raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert course_raw["minimum_csat"] == {"has_minimum": True, "detail": "2합 8"}
    assert rural_raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert future_raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert social_raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_pknu_attendance_is_separate_and_scaled_into_practical_stage():
    result = calculate(_row(199), _perfect_subjects(), {"unexcused_absence_days": 5})
    assert result.record_score == 397.6
    assert result.full_practical_total == 997.6


def test_pknu_second_grade_without_career_scores_995_on_course_track():
    subjects = [Subject(s.grade, s.semester, s.category, s.subject, s.credit, 2) for s in _perfect_subjects()[:12]]
    result = calculate(_row(205), subjects, {})
    assert result.record_score == 995.0
    assert result.full_practical_total == 995.0


def test_pknu_school_violence_measure_2_deducts_50_points():
    result = calculate(_row(207), _perfect_subjects(), {"school_violence_measure": 2})
    assert result.full_practical_total == 950.0


def test_pknu_social_consideration_i_is_non_calculation():
    result = calculate(_row(208), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "PKNU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_pknu_practical_track_uses_stage1_40_and_practical_60,
        test_pknu_course_tracks_use_course900_attendance100,
        test_pknu_attendance_is_separate_and_scaled_into_practical_stage,
        test_pknu_second_grade_without_career_scores_995_on_course_track,
        test_pknu_school_violence_measure_2_deducts_50_points,
        test_pknu_social_consideration_i_is_non_calculation,
    ]:
        test()
    print("pknu_formula_tests_ok")
