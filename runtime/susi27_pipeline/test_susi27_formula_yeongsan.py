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
    raw_score: object = None


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.department_rename_json,
               c.school_info_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='272'
    """
    return dict(con.execute(query).fetchone())


def _perfect_subjects():
    groups = ["국어", "영어", "수학", "사회", "과학", "한국사", "체육", "국어"]
    return [Subject(1, 1, group, f"{group}{idx}", 1, 1) for idx, group in enumerate(groups)]


def test_yeongsan_official_source_and_department_metadata():
    active_pdf = Path("source_files/pdfs_official/영산대학교/2027_영산대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/영산대학교.pdf")
    fetched_text = Path("verify_27_audit/fetched_pdfs/영산대학교.txt").read_text()

    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == hashlib.sha256(fetched_pdf.read_bytes()).hexdigest()
    assert "레저스포츠관광학과" in fetched_text
    assert "스포츠공무원학부" not in fetched_text

    row = _row()
    raw = json.loads(row["raw_json"])
    department_rename = json.loads(row["department_rename_json"])
    school_info = json.loads(row["school_info_json"])

    assert row["department"] == "레저스포츠관광학과"
    assert raw["학과명"] == "레저스포츠관광학과"
    assert row["admission_track"] == "실기"
    assert row["quota"] == "6"
    assert raw["정원"] == "6"
    assert department_rename["current_name"] == "레저스포츠관광학과"
    assert department_rename["normalized_name"] == "레저스포츠관광학과"
    assert department_rename["previous_name"] == "스포츠공무원학부"
    assert school_info["department_current"] == "레저스포츠관광학과"
    assert school_info["department_rename"]["current_name"] == "레저스포츠관광학과"


def test_yeongsan_full_score():
    row = _row()
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    meta = json.loads(row["admission_meta_json"])
    eligibility = json.loads(row["eligibility_json"])
    result = calculate(row, _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "YEONGSAN_2027_LEISURE_SPORTS_RECORD300_PRACTICAL700"
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_yeongsan_top_8_with_max_two_career_subjects_and_missing_grade9_fill():
    subjects = [
        Subject(1, 1, "국어", "국어", 1, 2),
        Subject(1, 1, "영어", "영어", 1, 3),
        Subject(1, 1, "수학", "수학", 1, 4),
        Subject(1, 1, "사회", "사회", 1, 5),
        Subject(1, 1, "과학", "과학", 1, 6),
        Subject(1, 1, "체육", "진로체육A", 1, None, "A"),
        Subject(1, 1, "체육", "진로체육B", 1, None, "B"),
        Subject(1, 1, "체육", "진로체육C", 1, None, "C"),
        Subject(1, 1, "기술가정", "기술", 1, 1),
    ]

    result = calculate(_row(), subjects, {"practical_score": 600})

    assert result.status == "ready"
    assert result.record_score == 286.875
    assert result.full_practical_total == 886.88
    used = [item["subject"] for item in result.selected_subjects]
    assert "진로체육C" not in used
    assert "기술" not in used
    assert "부족과목9등급" in used


def test_yeongsan_practical_event_scores_sum_two_350_point_events():
    result = calculate(_row(), _perfect_subjects(), {"practical_event_scores": [350, 347.2]})
    assert result.status == "ready"
    assert result.practical_full_score == 697.2
    assert result.full_practical_total == 997.2


def test_yeongsan_school_violence_single_measure_percent_deduction():
    result = calculate(_row(), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.full_practical_total == 950.0


def test_yeongsan_practical_absent_is_ineligible():
    result = calculate(_row(), _perfect_subjects(), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_yeongsan_official_source_and_department_metadata,
        test_yeongsan_full_score,
        test_yeongsan_top_8_with_max_two_career_subjects_and_missing_grade9_fill,
        test_yeongsan_practical_event_scores_sum_two_350_point_events,
        test_yeongsan_school_violence_single_measure_percent_deduction,
        test_yeongsan_practical_absent_is_ineligible,
    ]:
        test()
    print("yeongsan_formula_tests_ok")
