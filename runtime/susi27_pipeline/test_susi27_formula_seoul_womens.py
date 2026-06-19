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


def _row(university_id: str = "227"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json,
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    row = con.execute(query, (university_id,)).fetchone()
    if row is not None:
        return dict(row)
    fallback = con.execute(
        """
        select university_id, university, department, admission_track,
               score_logic_json, attendance_logic_json, practical_events_json,
               calculation_test_json, admission_meta_json, eligibility_json,
               normalization_status_json, school_info_json
          from susi_calculation_rules
         where university_id=?
        """,
        (university_id,),
    ).fetchone()
    return dict(fallback)


def _subjects(rank_grade=1):
    return [
        Subject(1, 1, "국어", "국어", 4, rank_grade),
        Subject(1, 1, "수학", "수학", 4, rank_grade),
        Subject(1, 1, "영어", "영어", 4, rank_grade),
        Subject(1, 1, "사회", "통합사회", 3, rank_grade),
        Subject(1, 1, "과학", "통합과학", 3, rank_grade),
    ]


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def test_swu_full_score_default_practical():
    result = calculate(_row(), _subjects(1), {})
    assert result.status == "ready"
    assert result.record_score == 60.0
    assert result.record_full_score == 60.0
    assert result.practical_full_score == 40.0
    assert result.full_practical_total == 100.0
    assert result.formula_key == "SWU_2027_SPORTS_RECORD60_PRACTICAL40"


def test_swu_practical_excellence_is_record40_practical60():
    result = calculate(_row("420"), _subjects(1), {})
    assert result.status == "ready"
    assert result.record_score == 40.0
    assert result.record_full_score == 40.0
    assert result.practical_full_score == 60.0
    assert result.full_practical_total == 100.0
    assert result.formula_key == "SWU_2027_SPORTS_PRACTICAL60_RECORD40"


def test_swu_reflects_all_rank_subjects_and_excludes_korean_history_and_career():
    subjects = [
        Subject(1, 1, "국어", "국어", 4, 1),
        Subject(1, 1, "영어", "영어", 2, 9),
        Subject(1, 1, "한국사", "한국사", 9, 1),
        Subject(2, 1, "과학", "진로과학", 5, None, "A"),
        Subject(3, 2, "수학", "3-2수학", 5, 1),
    ]
    result = calculate(_row(), subjects, {"practical_score": 20})
    assert result.status == "ready"
    assert result.record_score == 50.0
    assert result.full_practical_total == 70.0
    assert len(result.selected_subjects) == 2
    assert result.warnings == ["진로/성취 과목 미반영: 2-1 진로과학(A)"]


def test_swu_converts_three_raw_practical_events_with_base_score():
    result = calculate(_row(), _subjects(2), {"practical_event_scores": [100, 80, 0]})
    assert result.status == "ready"
    assert result.record_score == 59.0
    assert result.practical_full_score == 32.0
    assert result.full_practical_total == 91.0


def test_swu_school_violence_deduction_and_ineligible():
    result = calculate(_row(), _subjects(1), {"school_violence_measures": [2, 4]})
    assert result.status == "ready"
    assert result.full_practical_total == 80.0

    ineligible = calculate(_row(), _subjects(1), {"school_violence_measure": 7})
    assert ineligible.status == "school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_swu_barom_interview_is_non_calculation_track():
    result = calculate(_row("234"), _subjects(1), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SWU_2027_NON_CALCULATION_TRACK"
    assert result.record_score is None


def test_swu_db_minimum_csat_and_track_names_are_normalized():
    expected_tracks = {
        "227": "교과우수자전형_체육",
        "234": "바롬인재면접전형",
    }
    for uid, track in expected_tracks.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")
        school_info = _json(row, "school_info_json")
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert school_info["admission_track_current"] == track
        assert school_info["department_current"] == "스포츠운동과학과"


if __name__ == "__main__":
    for test in [
        test_swu_full_score_default_practical,
        test_swu_practical_excellence_is_record40_practical60,
        test_swu_reflects_all_rank_subjects_and_excludes_korean_history_and_career,
        test_swu_converts_three_raw_practical_events_with_base_score,
        test_swu_school_violence_deduction_and_ineligible,
        test_swu_barom_interview_is_non_calculation_track,
        test_swu_db_minimum_csat_and_track_names_are_normalized,
    ]:
        test()
    print("swu_formula_tests_ok")
