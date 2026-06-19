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
         where d.university_id='255'
    """
    return dict(con.execute(query).fetchone())


def _perfect_subjects():
    return [
        Subject(1, 1, "국어", "국어", 3, 1),
        Subject(1, 1, "영어", "영어", 3, 1),
        Subject(1, 1, "한국사", "한국사", 3, 1),
    ]


def test_sookmyung_full_score_default_practical():
    result = calculate(_row(), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SOOKMYUNG_2027_ART_CREATIVE_PE_RECORD400_PRACTICAL600"


def test_sookmyung_regular_and_career_weighted_converted_grade():
    subjects = [
        Subject(1, 1, "국어", "국어1", 2, 2),
        Subject(1, 2, "영어", "영어1", 3, 4),
        Subject(2, 1, "사회", "사회1", 5, 6),
        Subject(3, 2, "국어", "심화국어", 2, None, "A"),
        Subject(3, 2, "영어", "진로영어", 2, None, "B"),
    ]
    result = calculate(_row(), subjects, {"practical_score": 500})
    assert result.status == "ready"
    assert result.reflected_average_grade == 4.08
    assert result.record_score == 276.8
    assert result.full_practical_total == 776.8


def test_sookmyung_ignores_second_foreign_language_and_requires_each_group():
    subjects = [
        Subject(1, 1, "국어", "국어", 3, 1),
        Subject(1, 1, "영어", "영어", 3, 1),
        Subject(1, 1, "제2외국어", "일본어", 3, 1),
    ]
    result = calculate(_row(), subjects, {})
    assert result.status == "missing_required_subjects_ineligible"
    assert result.full_practical_total is None
    assert "사회" in result.warnings[0]


def test_sookmyung_practical_events_and_school_violence_cumulative_cap():
    result = calculate(
        _row(),
        _perfect_subjects(),
        {"practical_event_scores": [110, 110, 200, 180], "school_violence_measures": [1, 4, 8]},
    )
    assert result.status == "ready"
    assert result.full_practical_total == 900.0


def test_sookmyung_practical_score_respects_official_minimum():
    result = calculate(_row(), _perfect_subjects(), {"practical_score": 0})
    assert result.status == "ready"
    assert result.practical_full_score == 120.0
    assert result.full_practical_total == 520.0


def test_sookmyung_practical_absent_is_ineligible():
    result = calculate(_row(), _perfect_subjects(), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


def test_sookmyung_current_db_matches_official_minimum_csat():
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
        test_sookmyung_full_score_default_practical,
        test_sookmyung_regular_and_career_weighted_converted_grade,
        test_sookmyung_ignores_second_foreign_language_and_requires_each_group,
        test_sookmyung_practical_events_and_school_violence_cumulative_cap,
        test_sookmyung_practical_score_respects_official_minimum,
        test_sookmyung_practical_absent_is_ineligible,
        test_sookmyung_current_db_matches_official_minimum_csat,
    ]:
        test()
    print("sookmyung_formula_tests_ok")
