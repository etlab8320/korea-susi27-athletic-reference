from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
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


def _json(value):
    return json.loads(value or "{}")


def _perfect_subjects():
    groups = ["국어", "영어", "사회", "한국사"] * 3
    return [
        Subject(1 if index < 4 else 2 if index < 8 else 3, 1, group, f"{group}{index}", 1, 1)
        for index, group in enumerate(groups)
    ]


def test_yeungnam_official_source_and_quotas():
    active_pdf = Path("source_files/pdfs_official/영남대학교/2027_영남대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/영남대학교.pdf")
    active_text = Path("texts/pdfs_official__영남대학교__2027_영남대학교_수시모집요강.txt")
    fetched_text = Path("verify_27_audit/fetched_pdfs/영남대학교.txt")

    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == hashlib.sha256(fetched_pdf.read_bytes()).hexdigest()
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == hashlib.sha256(fetched_text.read_bytes()).hexdigest()

    sports = _row(270)
    adapted = _row(288)
    assert sports["department"] == "체육학전공"
    assert sports["quota"] == "38"
    assert _json(sports["raw_json"])["정원"] == "38"
    assert adapted["department"] == "특수체육교육과"
    assert adapted["admission_track"] == "일반학생"
    assert adapted["quota"] == "8"
    assert _json(adapted["raw_json"])["정원"] == "8"


def test_yeungnam_sports_practical_track_components():
    row = _row(270)
    result = calculate(row, _perfect_subjects(), {})
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    meta = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    practical = _json(row["practical_events_json"])

    assert result.status == "ready"
    assert result.formula_key == "YEUNGNAM_2027_SPORTS_PRACTICAL_COURSE288_ATT16_EFFORT16_PRACTICAL480"
    assert result.record_score == 320.0
    assert result.record_full_score == 320.0
    assert result.practical_full_score == 480.0
    assert result.full_practical_total == 800.0
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["formula_key"] == "YEUNGNAM_2027_SPORTS_PRACTICAL_COURSE288_ATT16_EFFORT16_PRACTICAL480"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert score_logic["grade_points"]["2"] == "284.48"
    assert score_logic["subject_flags"]["과학"] == "X"
    assert [event["name"] for event in practical["events"]] == ["제자리멀리뛰기", "사이드스텝", "기본점수"]
    assert practical["practical_full_score"] == "480"


def test_yeungnam_adapted_physical_education_general_components():
    row = _row(288)
    result = calculate(row, _perfect_subjects(), {})
    score_logic = _json(row["score_logic_json"])
    meta = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    practical = _json(row["practical_events_json"])

    assert result.status == "ready"
    assert result.formula_key == "YEUNGNAM_2027_GENERAL_COURSE720_ATT40_EFFORT40"
    assert result.record_score == 800.0
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 800.0
    assert score_logic["formula_key"] == "YEUNGNAM_2027_GENERAL_COURSE720_ATT40_EFFORT40"
    assert score_logic["grade_points"]["2"] == "711.2"
    assert score_logic["minimum_csat"] == {"has_minimum": True, "detail": "상위 2개영역 합 9 이내"}
    assert meta["minimum_csat"] == {"has_minimum": True, "detail": "상위 2개영역 합 9 이내"}
    assert eligibility["minimum_csat"] == {"has_minimum": True, "detail": "상위 2개영역 합 9 이내"}
    assert practical["no_practical"] is True


def test_yeungnam_school_violence_deducts_highest_measure():
    sports = calculate(_row(270), _perfect_subjects(), {"school_violence_measures": [1, 4, 8]})
    adapted = calculate(_row(288), _perfect_subjects(), {"school_violence_measures": [1, 4, 8]})

    assert sports.full_practical_total == 750.0
    assert adapted.full_practical_total == 750.0
    assert sports.selected_subjects[-1]["subject"] == "학교폭력 감점"
    assert sports.selected_subjects[-1]["point"] == -50.0


if __name__ == "__main__":
    for test in [
        test_yeungnam_official_source_and_quotas,
        test_yeungnam_sports_practical_track_components,
        test_yeungnam_adapted_physical_education_general_components,
        test_yeungnam_school_violence_deducts_highest_measure,
    ]:
        test()
    print("yeungnam_formula_tests_ok")
