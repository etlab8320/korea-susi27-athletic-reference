from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

OFFICIAL_PDF_SHA256 = "22a0bc5971ce98441cd2536d3992d4b5791275bdca83518596dae4bccab74a61"
FETCHED_TEXT_SHA256 = "4e5b499692dba02e4868324bac2cf5cb589f44f4d430e096876ff558f337d219"
OFFICIAL_MINIMUM_CSAT = "국어, 수학, 영어, 탐구(사회 또는 과학탐구 1과목) 중 2개 영역 등급 합 6 이내"
HUFS_GRADE_POINTS = {
    "1": "1000.0",
    "2": "960.0",
    "3": "890.0",
    "4": "770.0",
    "5": "600.0",
    "6": "400.0",
    "7": "230.0",
    "8": "110.0",
    "9": "0.0",
}


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(value):
    return json.loads(value)


def _row(uid="376"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (uid,)).fetchone())


def _subjects():
    return [
        Subject(1, 1, "국어", "국어", rank_grade=1, raw_score=89),
        Subject(1, 2, "수학", "수학", rank_grade=2, raw_score=91),
        Subject(2, 1, "영어", "영어", rank_grade=3, raw_score=83),
        Subject(2, 2, "사회", "사회", rank_grade=4, raw_score=79),
        Subject(3, 1, "과학", "과학", rank_grade=5, raw_score=74),
        Subject(3, 1, "한국사", "한국사", rank_grade=6, raw_score=65),
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement="A"),
        Subject(2, 2, "영어", "진로영어", rank_grade=None, achievement="B"),
        Subject(3, 1, "사회", "진로사회", rank_grade=None, achievement="C"),
        Subject(3, 2, "수학", "미반영학기", rank_grade=1, raw_score=100),
        Subject(2, 1, "제2외국어", "미반영교과", rank_grade=1, raw_score=100),
    ]


def _perfect_subjects():
    rows = []
    for grade, semester in [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]:
        rows.extend([
            Subject(grade, semester, "국어", f"국어{grade}{semester}", rank_grade=1, raw_score=100),
            Subject(grade, semester, "수학", f"수학{grade}{semester}", rank_grade=1, raw_score=100),
            Subject(grade, semester, "영어", f"영어{grade}{semester}", rank_grade=1, raw_score=100),
            Subject(grade, semester, "사회", f"사회{grade}{semester}", rank_grade=1, raw_score=100),
            Subject(grade, semester, "과학", f"과학{grade}{semester}", rank_grade=1, raw_score=100),
            Subject(grade, semester, "한국사", f"한국사{grade}{semester}", rank_grade=1, raw_score=100),
        ])
    rows.append(Subject(3, 1, "국어", "진로A", rank_grade=None, achievement="A"))
    return rows


def test_hufs_full_score():
    result = calculate(_row(), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "HUFS_2027_RECOMMENDATION_RECORD1000"
    assert any("2개 영역 등급 합 6 이내" in item for item in result.evidence)


def test_hufs_uses_higher_of_grade_or_raw_score_and_career_achievement():
    result = calculate(_row(), _subjects(), {})
    used = [item["subject"] for item in result.selected_subjects]
    assert result.status == "ready"
    assert result.record_score == 834.444444
    assert "미반영학기" not in used
    assert "미반영교과" not in used
    assert next(item for item in result.selected_subjects if item["subject"] == "수학")["point"] == 1000
    assert next(item for item in result.selected_subjects if item["subject"] == "진로영어")["point"] == 960


def test_hufs_school_violence_is_ineligible_for_recommendation():
    result = calculate(_row(), _perfect_subjects(), {"school_violence_measure": 1})
    assert result.status == "school_violence_ineligible"
    assert result.full_practical_total is None
    assert any("지원 불가" in warning for warning in result.warnings)


def test_hufs_requires_all_six_subject_groups():
    result = calculate(_row(), _perfect_subjects()[:5], {})
    assert result.status == "missing_record_subjects"
    assert result.record_score is None


def test_hufs_official_source_hashes_are_locked():
    active_pdf = "source_files/pdfs_official/한국외국어대학교/2027_한국외국어대학교_수시모집요강.pdf"
    fetched_pdf = "verify_27_audit/fetched_pdfs/한국외국어대학교.pdf"
    fetched_text = "verify_27_audit/fetched_pdfs/한국외국어대학교.txt"
    assert _sha256(active_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(fetched_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(fetched_text) == FETCHED_TEXT_SHA256


def test_hufs_current_db_matches_official_minimum_csat_for_relevant_tracks():
    for uid in ["373", "376"]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        assert raw["수능최저"] == "O"
        assert raw["최저기준"] == OFFICIAL_MINIMUM_CSAT
        assert score_logic["minimum_csat"] == {
            "has_minimum": True,
            "detail": OFFICIAL_MINIMUM_CSAT,
        }

    essay = _json(_row("373")["score_logic_json"])
    assert essay["calculation_readiness"] == "non_calculation_track_with_clear_reason"
    assert essay["stage_weights"]["stage2_other"] == "100"

    recommendation = _json(_row("376")["score_logic_json"])
    assert recommendation["calculation_readiness"] == "ready_for_sample_calculation"
    assert recommendation["calculation_scope"] == "ready_for_sample_calculation"
    assert recommendation["formula_key"] == "HUFS_2027_RECOMMENDATION_RECORD1000"
    assert recommendation["stage_weights"]["stage2_record"] == "100"
    assert recommendation["grade_points"] == HUFS_GRADE_POINTS


if __name__ == "__main__":
    for test in [
        test_hufs_full_score,
        test_hufs_uses_higher_of_grade_or_raw_score_and_career_achievement,
        test_hufs_school_violence_is_ineligible_for_recommendation,
        test_hufs_requires_all_six_subject_groups,
        test_hufs_official_source_hashes_are_locked,
        test_hufs_current_db_matches_official_minimum_csat_for_relevant_tracks,
    ]:
        test()
    print("hufs_formula_tests_ok")
