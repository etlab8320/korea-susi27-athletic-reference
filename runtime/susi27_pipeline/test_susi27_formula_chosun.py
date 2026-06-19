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
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    course_type: str = "일반"


def _row(uid):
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
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _subjects(rank_grade=1, achievement="A", include_career=True):
    rows = [
        Subject(1, 1, "국어", "국어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "수학", "수학", 4, rank_grade, None, "공통"),
        Subject(1, 1, "영어", "영어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "사회", "통합사회", 3, rank_grade, None, "공통"),
        Subject(1, 1, "과학", "통합과학", 3, rank_grade, None, "공통"),
        Subject(1, 1, "한국사", "한국사", 3, rank_grade, None, "공통"),
        Subject(2, 1, "국어", "문학", 4, rank_grade, None, "일반"),
        Subject(2, 1, "영어", "영어I", 4, rank_grade, None, "일반"),
        Subject(2, 1, "사회", "사회문화", 3, rank_grade, None, "일반"),
    ]
    if include_career:
        rows.extend([
            Subject(3, 1, "국어", "심화국어", 2, None, achievement, "진로"),
            Subject(3, 1, "영어", "진로영어", 2, None, achievement, "진로"),
            Subject(3, 1, "과학", "생활과과학", 2, None, achievement, "진로"),
        ])
    return rows


def test_chosun_student_course_general_record500():
    result = calculate(_row(353), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "CHOSUN_2027_OFFICIAL_RECORD500_PRACTICAL500"
    assert result.record_score == 500.0
    assert result.record_full_score == 500.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 500.0


def test_chosun_student_course_general_stores_official_record_metadata():
    row = _row(353)
    score_logic = _json(row["score_logic_json"])

    assert score_logic["grade_points"] == {
        "1": 40,
        "2": 36,
        "3": 32,
        "4": 28,
        "5": 24,
        "6": 20,
        "7": 16,
        "8": 12,
        "9": 0,
    }
    assert score_logic["subject_groups"] == ["국어", "수학", "영어", "사회", "과학", "한국사"]
    assert score_logic["max_career_subjects"] == 3
    assert score_logic["semester_limit"] == "3학년 1학기"


def test_chosun_practical_lifecare_row_uses_record500_practical500():
    result = calculate(_row(333), _subjects(rank_grade=2, achievement="B"), {})
    assert result.status == "ready"
    assert result.record_score == 494.0
    assert result.record_full_score == 500.0
    assert result.practical_full_score == 500.0
    assert result.full_practical_total == 994.0


def test_chosun_missing_career_subjects_are_zero():
    result = calculate(_row(353), _subjects(include_career=False), {})
    assert result.status == "ready"
    assert result.record_score == 490.0


def test_chosun_sports_industry_practical_uses_confirmed_general_subtrack():
    row = _row(332)
    practical_events = _json(row["practical_events_json"])
    raw = _json(row["raw_json"])

    assert row["q_status"] == "plugin_ready"
    assert raw["practical_subtrack"] == "일반실기"
    assert practical_events["practical_applicability"] == "requires_subtrack_split"
    assert [(item["subtrack"], item["quota"]) for item in practical_events["events"]] == [
        ("일반실기", 11),
        ("테니스", 2),
    ]

    result = calculate(row, _subjects(), {})
    assert result.status == "ready"
    assert result.full_practical_total == 1000.0


def test_chosun_practical_track_does_not_score_attendance():
    result = calculate(
        _row(332),
        _subjects(rank_grade=2, achievement="B"),
        {"chosun_practical_subtrack": "일반실기", "unexcused_absence_days": 2},
    )
    assert result.status == "ready"
    assert result.record_score == 494.0
    assert result.full_practical_total == 994.0
    assert not any("출결" in item["subject"] for item in result.selected_subjects)


def test_chosun_general_practical_event_scores_apply_official_075_multiplier():
    result = calculate(
        _row(332),
        _subjects(),
        {
            "chosun_practical_subtrack": "일반실기",
            "practical_event_scores": [20, 20, 20],
        },
    )

    assert result.status == "ready"
    assert result.full_practical_total == 970.0


def test_chosun_practical_rows_store_course_and_attendance_split():
    for uid in [332, 333]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        attendance_logic = _json(row["attendance_logic_json"])
        admission = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert raw["내신교과"] == "100"
        assert raw["내신출결"] == ""
        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["career_points"] == {
            "A": "10",
            "B": "8",
            "C": "6",
            "missing": "0",
        }
        assert score_logic["record_breakdown"] == {
            "base_points": "450",
            "regular_max": "40",
            "career_max": "10",
            "attendance": "미반영",
            "record_total": "500",
        }
        assert attendance_logic["attendance_full_score"] == "0"
        assert attendance_logic["calculation_status"] == "no_separate_attendance_component"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_chosun_lifecare_rows_keep_official_unit_metadata():
    for uid in [333, 356]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        assert row["department"] == "라이프케어(체육학과 전공자율선택)"
        assert raw["공식모집단위"] == "라이프케어"
        assert raw["공식세부전공"] == "체육학과"
    assert _row(333)["quota"] == "25"
    assert _row(356)["quota"] == "142"


def test_chosun_school_violence_deduction_and_ineligible():
    deducted = calculate(_row(353), _subjects(), {"school_violence_measure": 7})
    assert deducted.status == "ready"
    assert deducted.full_practical_total == 465.0
    ineligible = calculate(_row(353), _subjects(), {"school_violence_measure": 8})
    assert ineligible.status == "chosun_school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_chosun_hakjong_is_non_calculation():
    result = calculate(_row(354), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "CHOSUN_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_chosun_student_course_general_record500,
        test_chosun_student_course_general_stores_official_record_metadata,
        test_chosun_practical_lifecare_row_uses_record500_practical500,
        test_chosun_missing_career_subjects_are_zero,
        test_chosun_sports_industry_practical_uses_confirmed_general_subtrack,
        test_chosun_practical_track_does_not_score_attendance,
        test_chosun_general_practical_event_scores_apply_official_075_multiplier,
        test_chosun_practical_rows_store_course_and_attendance_split,
        test_chosun_lifecare_rows_keep_official_unit_metadata,
        test_chosun_school_violence_deduction_and_ineligible,
        test_chosun_hakjong_is_non_calculation,
    ]:
        test()
    print("chosun_formula_tests_ok")
