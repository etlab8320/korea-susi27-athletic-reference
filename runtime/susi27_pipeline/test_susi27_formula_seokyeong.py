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
         where d.university_id='221'
    """
    return dict(con.execute(query).fetchone())


def _subjects(grade=1):
    rows = []
    for category in ["국어", "영어", "수학", "사회"]:
        for index in range(3):
            rows.append(Subject(index // 2 + 1, index % 2 + 1, category, f"{category}{index}", 1, grade))
    return rows


def test_seokyeong_full_score_uses_four_record_groups_only():
    subjects = _subjects(1)
    subjects.extend([
        Subject(1, 1, "과학", "통합과학", 5, 1),
        Subject(2, 1, "국어", "진로국어", 5, None, "A"),
    ])
    result = calculate(_row(), subjects, {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SEOKYEONG_2027_SPORTSTECH_RECORD200_PRACTICAL800"


def test_seokyeong_selects_top3_per_group_and_empty_group_is_zero():
    subjects = []
    for grade in [1, 2, 4, 9]:
        subjects.append(Subject(1, 1, "국어", f"국어{grade}", 1, grade))
    for category in ["영어", "수학"]:
        for index in range(3):
            subjects.append(Subject(1, 1, category, f"{category}{index}", 1, 1))
    result = calculate(_row(), subjects, {})
    assert result.status == "ready"
    assert result.record_score == 149.3333
    empty_groups = [item for item in result.selected_subjects if item.get("source") == "official_empty_group_zero"]
    assert empty_groups[0]["category"] == "사회"


def test_seokyeong_comparative_record_for_no_student_record():
    result = calculate(_row(), [], {"practical_score": 784})
    assert result.status == "ready"
    assert result.record_score == 196.0
    assert result.practical_full_score == 784.0
    assert result.full_practical_total == 980.0


def test_seokyeong_school_violence_cumulative_deduction():
    result = calculate(_row(), _subjects(1), {"school_violence_measures": [3, 4, 9]})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.full_practical_total == 900.0


def test_seokyeong_practical_absent_zeroes_final_practical():
    result = calculate(_row(), _subjects(1), {"practical_absent": True})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 200.0


def test_seokyeong_current_db_matches_official_minimum_csat():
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
        test_seokyeong_full_score_uses_four_record_groups_only,
        test_seokyeong_selects_top3_per_group_and_empty_group_is_zero,
        test_seokyeong_comparative_record_for_no_student_record,
        test_seokyeong_school_violence_cumulative_deduction,
        test_seokyeong_practical_absent_zeroes_final_practical,
        test_seokyeong_current_db_matches_official_minimum_csat,
    ]:
        test()
    print("seokyeong_formula_tests_ok")
