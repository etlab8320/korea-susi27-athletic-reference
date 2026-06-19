from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "83f3a5031bfede28b5ad4e26bb0f74844ae5eee9f29b666b859e9b1670f98a68"
OFFICIAL_TEXT_SHA256 = "35bef5c96bb8c1e2ec6bfdc8b9bedf66571dfce665c7dc3ff8933c4bf7c9559f"
OFFICIAL_GRADE_POINTS = {
    "1": "400.0",
    "2": "400.0",
    "3": "396.0",
    "4": "396.0",
    "5": "392.0",
    "6": "360.0",
    "7": "360.0",
    "8": "280.0",
    "9": "280.0",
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
    raw_score: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.admission_meta_json, c.eligibility_json,
               c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_sahmyook_school_recommendation_grade_points_match_official_scaled_table():
    row = _row(212)
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    attendance_logic = json.loads(row["attendance_logic_json"])

    for grade, point in OFFICIAL_GRADE_POINTS.items():
        assert raw[f"{grade}등급점수"] == point
    assert score_logic["grade_points"] == OFFICIAL_GRADE_POINTS
    assert score_logic["stage_weights"]["stage2_record"] == "40"
    assert score_logic["stage_weights"]["stage2_practical"] == "60"
    assert score_logic["record_components"] == {
        "attendance_full_score": 0,
        "attendance_policy": "별도 출결 점수 없음",
        "course_ratio_within_record": "100%",
        "student_record_full_score": 400,
    }
    assert attendance_logic["calculation_status"] == "no_separate_attendance_component"
    assert attendance_logic["attendance_full_score"] == "0"


def test_sahmyook_school_recommendation_uses_best_two_subject_groups():
    transcript = [
        Subject(1, 1, "국어", "국어", 3, 2),
        Subject(1, 1, "영어", "영어", 3, 5),
        Subject(1, 1, "수학", "수학", 3, 6),
        Subject(1, 1, "사회", "한국사", 3, 8),
        Subject(1, 1, "과학", "통합과학", 3, 9),
    ]
    result = calculate(_row(212), transcript, {})

    assert result.status == "ready"
    assert result.formula_key == "SAHMYOOK_2027_SCHOOL_RECOMMENDATION_PE_TOP2_GROUPS"
    assert result.record_score == 396.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 996.0
    assert {item["category"] for item in result.selected_subjects} == {"국어", "영어"}


def test_sahmyook_official_source_hashes_are_stored():
    for uid in (212, 220):
        row = _row(uid)
        score_logic = json.loads(row["score_logic_json"])
        school_info = json.loads(row["school_info_json"])

        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert _sha256(row["pdf_rel_path"]) == OFFICIAL_PDF_SHA256
        assert _sha256(row["text_path"]) == OFFICIAL_TEXT_SHA256


def test_sahmyook_db_formula_keys_and_minimum_csat_are_normalized():
    expected_keys = {
        212: "SAHMYOOK_2027_SCHOOL_RECOMMENDATION_PE_TOP2_GROUPS",
        220: "SAHMYOOK_2027_PASTOR_RECOMMENDATION_PE_NON_CALCULATION",
    }
    for uid, formula_key in expected_keys.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission_meta = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])
        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_sahmyook_pastor_recommendation_pe_is_non_calculation():
    result = calculate(_row(220), [Subject(1, 1, "국어", "국어", 3, 1)], {})

    assert result.status == "non_calculation_track"
    assert result.formula_key == "SAHMYOOK_2027_PASTOR_RECOMMENDATION_PE_NON_CALCULATION"


if __name__ == "__main__":
    test_sahmyook_school_recommendation_grade_points_match_official_scaled_table()
    test_sahmyook_school_recommendation_uses_best_two_subject_groups()
    test_sahmyook_official_source_hashes_are_stored()
    test_sahmyook_db_formula_keys_and_minimum_csat_are_normalized()
    test_sahmyook_pastor_recommendation_pe_is_non_calculation()
    print("sahmyook_formula_tests_ok")
