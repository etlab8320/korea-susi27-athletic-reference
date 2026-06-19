from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/안양대학교/2027_안양대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__안양대학교__2027_안양대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "37291f2a73f27b90cd8d71b5349fcb4e154047b2829f3426a5f6a3d9860a8751"
OFFICIAL_TEXT_SHA256 = "c7e6b9a62c3869f44517098ba6371bcaf61c3005a2909c37e52f78357b25126b"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(university_id: str = "269"):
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
    return dict(con.execute(query, (university_id,)).fetchone())


def _perfect_subjects():
    groups = ["국어", "수학", "영어", "사회", "한국사"] * 3
    return [
        Subject(1 + index // 10, 1 + (index // 5) % 2, group, f"{group}{index}", 2, 1)
        for index, group in enumerate(groups[:12])
    ]


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_anyang_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_anyang_current_db_matches_official_2027_susi_claims():
    absent = _row("268")
    absent_raw = json.loads(absent["raw_json"])
    absent_score = json.loads(absent["score_logic_json"])
    sports = _row("269")
    sports_raw = json.loads(sports["raw_json"])
    sports_score = json.loads(sports["score_logic_json"])
    sports_admission = json.loads(sports["admission_meta_json"])
    sports_eligibility = json.loads(sports["eligibility_json"])

    assert absent["department"] == "스포츠계열자유전공"
    assert absent["admission_track"] == "실기우수자"
    assert absent["quota"] == "0"
    assert absent_raw["정원"] == "0"
    assert absent_score["formula_key"] == "ANYANG_2027_NOT_IN_OFFICIAL_GUIDE"
    assert absent_score["calculation_scope"] == "do_not_calculate_absent_row"

    assert sports["department"] == "스포츠과학과"
    assert sports["admission_track"] == "실기우수자"
    assert sports["quota"] == "22"
    assert sports_raw["정원"] == "22"
    assert sports_raw["수능최저"] == "없음"
    assert sports_raw["최저기준"] == "없음"
    assert sports_score["formula_key"] == "ANYANG_2027_SPORTS_SCIENCE_RECORD400_PRACTICAL600"
    assert sports_score["top_subject_count"] == 12
    assert sports_score["top_n"] == 12
    assert sports_score["credit_weighted"] is True
    assert sports_score["subject_flags"] == {
        "국어": "O",
        "수학": "O",
        "영어": "O",
        "사회": "O",
        "과학": "",
        "한국사": "O",
        "기타": "",
    }
    assert sports_score["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert sports_admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert sports_eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_anyang_sports_science_full_score():
    result = calculate(_row("269"), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "ANYANG_2027_SPORTS_SCIENCE_RECORD400_PRACTICAL600"


def test_anyang_selects_top_12_until_third_grade_first_semester():
    subjects = _perfect_subjects()
    subjects.append(Subject(1, 1, "과학", "통합과학", 20, 1))
    subjects.append(Subject(3, 2, "국어", "3-2국어", 20, 1))
    subjects.append(Subject(3, 1, "사회", "진로사회", 20, None, "A"))
    subjects.append(Subject(3, 1, "수학", "낮은수학", 2, 9))

    result = calculate(_row("269"), subjects, {"practical_score": 0})

    assert result.status == "ready"
    assert result.record_score == 400.0
    assert len(result.selected_subjects) == 12
    subjects_used = {item["subject"] for item in result.selected_subjects}
    assert "통합과학" not in subjects_used
    assert "3-2국어" not in subjects_used
    assert "진로사회" not in subjects_used
    assert "낮은수학" not in subjects_used


def test_anyang_practical_event_scores_scale_to_600():
    result = calculate(_row("269"), _perfect_subjects(), {"practical_event_scores": [100, 98]})
    assert result.status == "ready"
    assert result.practical_full_score == 594.0
    assert result.full_practical_total == 994.0


def test_anyang_school_violence_deductions_are_summed_and_scaled():
    result = calculate(_row("269"), _perfect_subjects(), {"school_violence_measures": [4, 8]})
    assert result.status == "ready"
    assert result.full_practical_total == 870.0


def test_anyang_practical_absent_is_ineligible():
    result = calculate(_row("269"), _perfect_subjects(), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


def test_anyang_free_major_row_stays_non_calculation():
    result = calculate(_row("268"), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "ANYANG_2027_NOT_IN_OFFICIAL_GUIDE"


if __name__ == "__main__":
    for test in [
        test_anyang_official_source_hashes_are_locked,
        test_anyang_current_db_matches_official_2027_susi_claims,
        test_anyang_sports_science_full_score,
        test_anyang_selects_top_12_until_third_grade_first_semester,
        test_anyang_practical_event_scores_scale_to_600,
        test_anyang_school_violence_deductions_are_summed_and_scaled,
        test_anyang_practical_absent_is_ineligible,
        test_anyang_free_major_row_stays_non_calculation,
    ]:
        test()
    print("anyang_formula_tests_ok")
