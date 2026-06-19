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
    raw_score: object = None
    a_distribution: object = None


def _row():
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
         where d.university_id='383'
    """
    return dict(con.execute(query).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _subjects(grades=None):
    grades = grades or [1] * 10
    groups = ["국어", "수학", "영어", "사회", "과학"] * 2
    semesters = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)] * 2
    return [
        Subject(grade=semesters[idx][0], semester=semesters[idx][1], category=group, subject=f"{group}{idx}", rank_grade=grade)
        for idx, (group, grade) in enumerate(zip(groups, grades))
    ]


def test_hannam_full_score():
    result = calculate(_row(), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "HANNAM_2027_SPORTS_PRACTICAL_RECORD400_PRACTICAL600"
    assert any("수능최저 없음" in item for item in result.evidence)


def test_hannam_record_uses_400_point_grade_table_top_10():
    result = calculate(_row(), _subjects([1, 2, 3, 4, 5, 6, 7, 8, 9, 1]), {"practical_score": 420})
    assert result.status == "ready"
    assert result.record_score == 330.4
    assert result.practical_full_score == 420.0
    assert result.full_practical_total == 750.4


def test_hannam_record_limits_career_subjects_to_top_3():
    regular = [
        Subject(1, 1, "국어", "일반1", rank_grade=2),
        Subject(1, 2, "수학", "일반2", rank_grade=2),
        Subject(2, 1, "영어", "일반3", rank_grade=2),
        Subject(2, 2, "사회", "일반4", rank_grade=2),
        Subject(3, 1, "과학", "일반5", rank_grade=2),
        Subject(1, 1, "국어", "일반6", rank_grade=2),
        Subject(1, 2, "영어", "일반7", rank_grade=2),
    ]
    career = [
        Subject(2, 1, "국어", f"진로A{idx}", rank_grade=None, achievement="A")
        for idx in range(1, 5)
    ]

    result = calculate(_row(), regular + career, {"practical_score": 0})

    assert result.status == "ready"
    assert result.record_score == 388.8
    assert len([row for row in result.selected_subjects if row["subject"].startswith("진로")]) == 3


def test_hannam_graduate_context_includes_grade3_semester2():
    subjects = [
        Subject(1, 1, "국어", f"상위{idx}", rank_grade=1)
        for idx in range(1, 10)
    ]
    subjects.append(Subject(3, 1, "영어", "예정자3-1저점", rank_grade=9))
    subjects.append(Subject(3, 2, "수학", "졸업자3-2고점", rank_grade=1))

    current = calculate(_row(), subjects, {"practical_score": 0})
    graduate = calculate(_row(), subjects, {"practical_score": 0, "is_graduate": True})

    assert current.status == "ready"
    assert current.record_score == 383.2
    assert all(row["subject"] != "졸업자3-2고점" for row in current.selected_subjects)
    assert graduate.status == "ready"
    assert graduate.record_score == 400.0
    assert any(row["subject"] == "졸업자3-2고점" for row in graduate.selected_subjects)


def test_hannam_practical_measurements_are_two_events_times_three():
    result = calculate(_row(), _subjects(), {"gender": "male", "long_jump_cm": 271, "shuttle_run_sec": 9.0})
    assert result.status == "ready"
    assert result.practical_full_score == 564.0
    assert result.full_practical_total == 964.0


def test_hannam_school_violence_deducts_from_total_not_attendance():
    result = calculate(_row(), _subjects(), {"school_violence_measure": 6})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 850.0


def test_hannam_current_subject_scope_matches_official_pdf():
    row = _row()
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")

    assert raw["기타과목반영"] == "X"
    assert raw["내신진로"] == "O"
    assert score_logic["career_subjects"] == "O"
    assert score_logic["subject_flags"]["기타"] == "X"
    assert score_logic["subject_flags"]["국어"] == "O"
    assert score_logic["subject_flags"]["수학"] == "O"
    assert score_logic["subject_flags"]["영어"] == "O"
    assert score_logic["subject_flags"]["사회"] == "O"
    assert score_logic["subject_flags"]["과학"] == "O"


def test_hannam_current_practical_events_match_official_pdf():
    practical = _json(_row(), "practical_events_json")

    assert [event["name"] for event in practical["events"]] == [
        "제자리 멀리뛰기",
        "10M 왕복달리기",
    ]
    assert practical["practical_full_score"] == "600"
    assert practical["practical_weight_percent"] == "60"
    assert practical["first_deduction"] == "9"


if __name__ == "__main__":
    for test in [
        test_hannam_full_score,
        test_hannam_record_uses_400_point_grade_table_top_10,
        test_hannam_practical_measurements_are_two_events_times_three,
        test_hannam_school_violence_deducts_from_total_not_attendance,
        test_hannam_current_subject_scope_matches_official_pdf,
        test_hannam_current_practical_events_match_official_pdf,
    ]:
        test()
    print("hannam_formula_tests_ok")
