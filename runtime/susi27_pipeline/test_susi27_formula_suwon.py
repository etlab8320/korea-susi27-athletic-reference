from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


FORMULA_KEY = "SUWON_2027_SPORTS_PRACTICAL_RECORD400_PRACTICAL600"
PDF_SHA256 = "1fbaa4864c123c6935855dae40cef3e913c06b5a19c8f065678fc0b2450ba80b"
TEXT_SHA256 = "4eb0953211cd05584bec4fa60cee9265714a774763aa329d0dc3a9a1b938fc23"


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
               c.eligibility_json, c.source_text_path
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='254'
    """
    return dict(con.execute(query).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _domain(category, grade, count=5, credit=1):
    return [Subject(1 + index // 2, 1 + index % 2, category, f"{category}{index}", credit, grade) for index in range(count)]


def test_suwon_full_score_default_practical():
    result = calculate(_row(), _domain("국어", 1) + _domain("수학", 1), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == FORMULA_KEY


def test_suwon_db_contract_matches_official_source():
    row = _row()
    raw = _json(row["raw_json"])
    score = _json(row["score_logic_json"])
    admission = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])

    pdf_path = Path(row["pdf_rel_path"])
    text_path = Path(row["source_text_path"])
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == PDF_SHA256
    assert hashlib.sha256(text_path.read_bytes()).hexdigest() == TEXT_SHA256

    assert raw["formula_key"] == FORMULA_KEY
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score["formula_key"] == FORMULA_KEY
    assert score["credit_weighted"] is True
    assert score["career_subjects"] == "X"
    assert score["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert score["school_violence_rule"] == {
        "1-3": 0,
        "4-5": -10,
        "6-7": -20,
        "8-9": -100,
        "multiple_measures": "highest_measure_only",
    }


def test_suwon_uses_best_two_domains_and_top5_with_credit_weight():
    subjects = []
    subjects += [Subject(1, 1, "국어", "국어1", 1, 1), Subject(1, 2, "국어", "국어9", 10, 9)]
    subjects += _domain("영어", 2, 5, 1)
    subjects += _domain("수학", 6, 5, 1)
    subjects += _domain("사회", 4, 5, 1)
    subjects += _domain("과학", 3, 5, 1)
    result = calculate(_row(), subjects, {"practical_score": 300})
    assert result.status == "ready"
    assert result.record_score == 391.0
    assert result.full_practical_total == 691.0
    domains = {item["domain"] for item in result.selected_subjects if "domain" in item}
    assert domains == {"영어", "사회(또는 과학)"}


def test_suwon_empty_second_domain_is_zero_and_achievement_ignored():
    subjects = _domain("국어", 1, 5)
    subjects.append(Subject(1, 1, "영어", "진로영어", 1, None, "A"))
    result = calculate(_row(), subjects, {"practical_event_scores": [100, 200, 50]})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.practical_full_score == 350.0
    assert result.full_practical_total == 550.0
    assert result.warnings == ["진로/성취 과목 미반영: 1-1 진로영어(A)"]


def test_suwon_school_violence_highest_measure_only():
    result = calculate(_row(), _domain("국어", 1) + _domain("수학", 1), {"school_violence_measures": [4, 6, 9]})
    assert result.status == "ready"
    assert result.full_practical_total == 900.0


def test_suwon_practical_absent_is_ineligible():
    result = calculate(_row(), _domain("국어", 1) + _domain("수학", 1), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_suwon_full_score_default_practical,
        test_suwon_uses_best_two_domains_and_top5_with_credit_weight,
        test_suwon_empty_second_domain_is_zero_and_achievement_ignored,
        test_suwon_school_violence_highest_measure_only,
        test_suwon_practical_absent_is_ineligible,
    ]:
        test()
    print("suwon_formula_tests_ok")
