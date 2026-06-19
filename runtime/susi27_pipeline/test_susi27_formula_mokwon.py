from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate

FORMULA_KEY = "MOKWON_2027_OFFICIAL_TOP5_CAREER3_DENOM785"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None
    course_type: str = "일반"


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1, achievement="A"):
    rows = []
    for idx, category in enumerate(["국어", "영어", "수학", "사회", "과학"]):
        rows.append(Subject(1, 1, category, f"{category}{idx}", 3, rank_grade, None))
    for idx in range(3):
        rows.append(Subject(2, 1, "국어", f"진로{idx}", 3, None, achievement))
    return rows


def test_mokwon_practical_track_uses_record100_practical900():
    result = calculate(_row(182), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "MOKWON_2027_OFFICIAL_TOP5_CAREER3_DENOM785"
    assert result.record_score == 100.0
    assert result.record_full_score == 100.0
    assert result.practical_full_score == 900.0
    assert result.full_practical_total == 1000.0


def test_mokwon_formula_keys_and_minimum_csat_are_normalized():
    for uid in (182, 183, 184):
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission_meta = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])

        assert score_logic["formula_key"] == FORMULA_KEY
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_mokwon_course_track_uses_denominator_785():
    result = calculate(_row(183), _subjects(rank_grade=2, achievement="B"), {})
    assert result.status == "ready"
    assert result.record_full_score == 1000.0
    assert result.record_score == 949.04
    assert result.full_practical_total == 949.04


def test_mokwon_regional_track_is_record_only():
    result = calculate(_row(184), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_mokwon_missing_career_subjects_fill_c_grade():
    rows = [Subject(1, 1, category, category, 3, 1, None) for category in ["국어", "영어", "수학", "사회", "과학"]]
    result = calculate(_row(183), rows, {})
    assert result.status == "ready"
    assert result.record_score == 961.78
    assert any(item.get("source") == "official_missing_career_c_grade" for item in result.selected_subjects)


def test_mokwon_career_subject_with_rank_grade_defaults_to_c_grade():
    rows = [Subject(1, 1, category, category, 3, 1, None) for category in ["국어", "영어", "수학", "사회"]]
    rows.extend([
        Subject(2, 1, "국어", "진로병기A", 3, 1, "A", None, "진로선택"),
        Subject(2, 1, "영어", "진로A", 3, None, "A", None, "진로선택"),
        Subject(2, 1, "사회", "진로B", 3, None, "B", None, "진로선택"),
    ])
    result = calculate(_row(183), rows, {})
    career = [item for item in result.selected_subjects if item.get("source") == "career_achievement"]
    assert result.status == "ready"
    assert result.record_score == 917.2
    assert [item["converted_grade"] for item in career] == [2, 3, 4]


def test_mokwon_graduate_includes_third_grade_second_semester_and_violence():
    rows = _subjects(rank_grade=9, achievement="C")
    rows.extend([
        Subject(3, 2, "국어", "국어3-2", 3, 1, None),
        Subject(3, 2, "영어", "영어3-2", 3, 1, None),
        Subject(3, 2, "수학", "수학3-2", 3, 1, None),
        Subject(3, 2, "사회", "사회3-2", 3, 1, None),
        Subject(3, 2, "과학", "과학3-2", 3, 1, None),
    ])
    result = calculate(_row(183), rows, {"is_graduate": True, "school_violence_measure": 8})
    assert result.status == "ready"
    assert result.record_score == 961.78
    assert result.full_practical_total == 911.78


if __name__ == "__main__":
    for test in [
        test_mokwon_practical_track_uses_record100_practical900,
        test_mokwon_course_track_uses_denominator_785,
        test_mokwon_regional_track_is_record_only,
        test_mokwon_missing_career_subjects_fill_c_grade,
        test_mokwon_career_subject_with_rank_grade_defaults_to_c_grade,
        test_mokwon_graduate_includes_third_grade_second_semester_and_violence,
    ]:
        test()
    print("mokwon_formula_tests_ok")
