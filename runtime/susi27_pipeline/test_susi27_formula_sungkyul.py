import hashlib
import json
from pathlib import Path
from dataclasses import dataclass
import sqlite3

from susi27_university_formula_plugins import calculate

EXPECTED_PDF_SHA256 = "65f26c125865bfdbbc08a18aec0e534941aadbf9c82ca1471c9f645b58f38ad0"
EXPECTED_TEXT_SHA256 = "5327287b7e1c9dc5d5fbbade8e898ef27745deb17aec18946ad0dc2bc8820503"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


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


def _subjects(rank_grade=1):
    groups = ["국어", "수학", "영어", "사회", "과학", "한국사"]
    return [Subject(grade=(index // 4) + 1, semester=(index % 2) + 1, category=groups[index % 6], subject=f"과목{index}", rank_grade=rank_grade) for index in range(12)]


def _json(value):
    return json.loads(value)


def test_sungkyul_official_sources_are_locked():
    pdf = Path("source_files/pdfs_official/성결대학교/2027_성결대학교_수시모집요강.pdf")
    text = Path("texts/pdfs_official__성결대학교__2027_성결대학교_수시모집요강.txt")

    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256


def test_sungkyul_practical_events_match_official_guide():
    expected = [
        {"full_score": 150, "name": "제자리 멀리뛰기"},
        {"full_score": 150, "name": "왕복 달리기 10M×4회"},
        {"full_score": 150, "name": "윗몸 일으키기"},
        {"full_score": 150, "name": "윗몸 앞으로 굽히기"},
    ]
    for uid in (248, 249):
        practical = _json(_row(uid)["practical_events_json"])
        assert practical["events"] == expected
        assert practical["practical_full_score"] == "600"
        assert practical["selection_rule"] == "4개 공통 실기종목 전체 반영"
        assert practical["absence_rule"] == "한 종목이라도 결시하면 불합격"


def test_sungkyul_db_formula_key_and_minimum_csat_are_normalized():
    for uid in (248, 249):
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        admission_meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["formula_key"] == "SUNGKYUL_2027_OFFICIAL_PE_RECORD400_PRACTICAL600"
        assert raw["formula_key"] == "SUNGKYUL_2027_OFFICIAL_PE_RECORD400_PRACTICAL600"


def test_sungkyul_rural_track_full_score():
    result = calculate(_row(248), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SUNGKYUL_2027_OFFICIAL_PE_RECORD400_PRACTICAL600"


def test_sungkyul_practical_track_full_score():
    result = calculate(_row(249), _subjects(), {})
    assert result.status == "ready"
    assert result.full_practical_total == 1000.0


def test_sungkyul_uses_official_400_point_average_table():
    result = calculate(_row(249), _subjects(rank_grade=2), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 4.5
    assert result.record_score == 395.0
    assert result.full_practical_total == 995.0


def test_sungkyul_practical_event_scores_are_summed_to_600():
    result = calculate(_row(249), _subjects(), {"practical_event_scores": [150, 147, 150, 150]})
    assert result.status == "ready"
    assert result.full_practical_total == 997.0


def test_sungkyul_school_violence_deduction_and_ineligible():
    deducted = calculate(_row(248), _subjects(), {"school_violence_measure": 4})
    ineligible = calculate(_row(248), _subjects(), {"school_violence_measure": 9})
    assert deducted.status == "ready"
    assert deducted.full_practical_total == 997.0
    assert ineligible.status == "sungkyul_school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_sungkyul_practical_absent_is_ineligible():
    result = calculate(_row(249), _subjects(), {"practical_event_absent": True})
    assert result.status == "sungkyul_practical_absent_ineligible"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_sungkyul_rural_track_full_score,
        test_sungkyul_db_formula_key_and_minimum_csat_are_normalized,
        test_sungkyul_practical_track_full_score,
        test_sungkyul_uses_official_400_point_average_table,
        test_sungkyul_practical_event_scores_are_summed_to_600,
        test_sungkyul_school_violence_deduction_and_ineligible,
        test_sungkyul_practical_absent_is_ineligible,
    ]:
        test()
    print("sungkyul_formula_tests_ok")
