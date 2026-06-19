from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate

EXPECTED_FORMULA_KEYS = {
    "177": "DEU_2027_OFFICIAL_SILGI_TOP12_RECORD_PRACTICAL",
    "179": "DEU_2027_OFFICIAL_SILGI_TOP12_RECORD_PRACTICAL",
    "180": "DEU_2027_SCHOOL_LIFE_HOLISTIC_NON_CALCULATION",
    "181": "DEU_2027_SCHOOL_LIFE_HOLISTIC_NON_CALCULATION",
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


def _subjects(rank_grade=1):
    rows = []
    categories = ["국어", "수학", "영어", "한국사", "사회", "과학"]
    for idx in range(14):
        category = categories[idx % len(categories)]
        rows.append(Subject(1 + (idx // 6), 1 + (idx % 2), category, f"{category}{idx}", 2, rank_grade, None, "일반"))
    rows.append(Subject(3, 2, "국어", "3-2 제외", 2, 1, None, "일반"))
    rows.append(Subject(3, 1, "한문", "한문 제외", 2, 1, None, "일반"))
    return rows


def test_deu_leisure_sports_top12_record300_practical700():
    result = calculate(_row(177), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "DEU_2027_OFFICIAL_SILGI_TOP12_RECORD_PRACTICAL"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_deu_formula_keys_and_minimum_csat_are_normalized():
    for uid, formula_key in EXPECTED_FORMULA_KEYS.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission_meta = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])

        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_deu_physical_education_top12_record300_practical700():
    result = calculate(_row(179), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.full_practical_total == 1000.0


def test_deu_career_subjects_convert_to_grades_and_fill_top12():
    rows = [Subject(1, 1, "국어", f"국어{i}", 2, 1, None, "일반") for i in range(10)]
    rows.extend([
        Subject(3, 1, "영어", "진로A", 2, None, "A", "진로"),
        Subject(3, 1, "사회", "진로B", 2, None, "B", "진로"),
    ])
    result = calculate(_row(177), rows, {})
    assert result.status == "ready"
    assert result.record_score == 294.0
    assert result.full_practical_total == 994.0


def test_deu_short_subject_pool_uses_only_actual_reflected_subjects():
    rows = [Subject(1, 1, "국어", "국어", 2, 1, None, "일반")]
    result = calculate(_row(177), rows, {})
    academic = [item for item in result.selected_subjects if item.get("source") == "rank_grade"]
    assert result.status == "ready"
    assert result.record_score == 25.0
    assert result.reflected_average_grade == 1.0
    assert len(academic) == 1
    assert "실제 반영과목 1개 점수만 합산" in result.warnings[0]


def test_deu_school_violence_total_deduction():
    result = calculate(_row(179), _subjects(), {"school_violence_measure": 4})
    assert result.status == "ready"
    assert result.full_practical_total == 964.0
    result = calculate(_row(179), _subjects(), {"school_violence_measure": 8})
    assert result.full_practical_total == 928.0


def test_deu_practical_absent_is_ineligible():
    result = calculate(_row(177), _subjects(), {"practical_event_absent": True})
    assert result.status == "deu_practical_absent_ineligible"
    assert result.full_practical_total is None


def test_deu_school_life_tracks_are_official_noncalc():
    for uid in (180, 181):
        result = calculate(_row(uid), _subjects(), {})
        assert result.status == "non_calculation_track"
        assert result.formula_key == "DEU_2027_SCHOOL_LIFE_HOLISTIC_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_deu_leisure_sports_top12_record300_practical700,
        test_deu_physical_education_top12_record300_practical700,
        test_deu_career_subjects_convert_to_grades_and_fill_top12,
        test_deu_short_subject_pool_uses_only_actual_reflected_subjects,
        test_deu_school_violence_total_deduction,
        test_deu_practical_absent_is_ineligible,
    ]:
        test()
    print("deu_formula_tests_ok")
