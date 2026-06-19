from dataclasses import dataclass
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
    raw_score: object = None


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


def _perfect_subjects():
    subjects = [
        Subject(1, 1, "국어", "국어1", 3, 1),
        Subject(2, 1, "영어", "영어1", 3, 1),
        Subject(3, 1, "수학", "수학1", 3, 1),
        Subject(1, 1, "사회", "사회1", 3, 2),
        Subject(1, 1, "과학", "과학1", 3, 2),
        Subject(2, 1, "국어", "화법과작문", 1, None, "A"),
        Subject(2, 1, "영어", "영어권문화", 1, None, "A"),
        Subject(3, 1, "수학", "기하", 1, None, "A"),
    ]
    return subjects


def _example_average_subjects():
    return [
        Subject(1, 1, "국어", "국어1", 4, 2),
        Subject(1, 2, "국어", "국어2", 4, 2),
        Subject(2, 1, "국어", "문학1", 4, 2),
        Subject(2, 2, "국어", "문학2", 4, 3),
        Subject(3, 1, "국어", "언어와매체", 3, 2),
        Subject(1, 1, "수학", "수학1", 4, 3),
        Subject(1, 2, "수학", "수학2", 4, 2),
        Subject(2, 1, "수학", "수학I1", 4, 3),
        Subject(2, 2, "수학", "수학I2", 4, 3),
        Subject(3, 1, "수학", "확률과통계", 4, 2),
        Subject(3, 1, "수학", "미적분", 4, 2),
        Subject(1, 1, "영어", "영어1", 4, 3),
        Subject(1, 2, "영어", "영어2", 4, 2),
        Subject(2, 1, "영어", "영어I1", 4, 3),
        Subject(2, 2, "영어", "영어I2", 4, 4),
        Subject(3, 1, "영어", "영어독해와작문", 4, 3),
        Subject(1, 1, "한국사", "한국사1", 3, 2),
        Subject(1, 2, "한국사", "한국사2", 3, 3),
        Subject(1, 1, "사회", "통합사회1", 4, 4),
        Subject(1, 2, "사회", "통합사회2", 4, 3),
        Subject(1, 1, "과학", "통합과학1", 4, 2),
        Subject(1, 2, "과학", "통합과학2", 4, 3),
        Subject(2, 1, "과학", "물리학I1", 3, 3),
        Subject(2, 2, "과학", "물리학I2", 3, 3),
        Subject(2, 1, "과학", "생명과학I1", 3, 3),
        Subject(2, 2, "과학", "생명과학I2", 3, 3),
        Subject(2, 1, "과학", "화학I1", 3, 3),
        Subject(2, 2, "과학", "화학I2", 3, 3),
        Subject(2, 1, "과학", "생활과과학", 1, None, "A"),
        Subject(2, 1, "과학", "물리학Ⅱ", 1, None, "A"),
        Subject(2, 1, "과학", "화학Ⅱ", 1, None, "A"),
    ]


def test_hallym_course_track_uses_course900_attendance100():
    result = calculate(_row(377), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "HALLYM_2027_OFFICIAL_COURSE900_ATTENDANCE100"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_hallym_official_example_top_three_subject_group_average():
    result = calculate(_row(377), _example_average_subjects(), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 2.52
    assert result.record_score == 839.12


def test_hallym_attendance_is_separate_from_course_score():
    result = calculate(_row(386), _perfect_subjects(), {"unexcused_absence_days": 4})
    assert result.status == "ready"
    assert result.record_score == 987.5
    attendance_rows = [item for item in result.selected_subjects if item.get("category") == "출결"]
    assert attendance_rows[0]["point"] == 87.5


def test_hallym_late_early_result_three_count_as_one_absence():
    result = calculate(_row(388), _perfect_subjects(), {"unexcused_late": 2, "unexcused_result": 1})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    attendance_rows = [item for item in result.selected_subjects if item.get("category") == "출결"]
    assert attendance_rows[0]["subject"] == "미인정 결석환산 1일"


def test_hallym_school_violence_deducts_from_total():
    result = calculate(_row(377), _perfect_subjects(), {"school_violence_measure": 6})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.full_practical_total == 930.0


def test_hallym_school_life_track_is_non_calculation():
    result = calculate(_row(387), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "HALLYM_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_hallym_course_track_uses_course900_attendance100,
        test_hallym_official_example_top_three_subject_group_average,
        test_hallym_attendance_is_separate_from_course_score,
        test_hallym_late_early_result_three_count_as_one_absence,
        test_hallym_school_violence_deducts_from_total,
        test_hallym_school_life_track_is_non_calculation,
    ]:
        test()
    print("hallym_formula_tests_ok")
