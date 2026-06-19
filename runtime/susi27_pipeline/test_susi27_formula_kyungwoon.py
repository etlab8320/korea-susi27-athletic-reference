import hashlib
import json
from pathlib import Path
from dataclasses import dataclass
import sqlite3

from susi27_university_formula_plugins import calculate

EXPECTED_PDF_SHA256 = "53786877b7d8cfa00eadf83a206a3c64d425c3eec7c226719c2d1bf63a5d9854"
EXPECTED_TEXT_SHA256 = "e7d53a599e86b1abf30cc8dbaa989950e8d1ac3b7925586f00e188d91875f73a"
KYUNGWOON_SOURCE_ROWS = ("40", "41", "42")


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
               c.normalization_status_json, c.eligibility_json,
               c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    subjects = []
    for category in ["국어", "영어", "수학"]:
        for index in range(2):
            subjects.append(Subject(1, index + 1, category, f"{category}{index}"))
    for category in ["사회", "과학", "한국사"]:
        subjects.append(Subject(2, 1, category, category))
    return subjects


def _career_subjects_exceeding_core_limit():
    subjects = [
        Subject(1, 1, "국어", f"진로국어{index}", rank_grade=None, achievement="A")
        for index in range(6)
    ]
    subjects.extend(
        Subject(1, 1, "수학", f"일반수학{index}", rank_grade=9, achievement=None)
        for index in range(3)
    )
    subjects.extend(
        Subject(2, 1, category, category, rank_grade=1, achievement=None)
        for category in ["사회", "과학", "한국사"]
    )
    return subjects


def _json(value):
    return json.loads(value)


def test_kyungwoon_official_sources_are_locked():
    pdf = Path("source_files/pdfs_official/경운대학교/2027_경운대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/경운대학교.pdf")
    text = Path("texts/pdfs_official__경운대학교__2027_경운대학교_수시모집요강.txt")

    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(fetched_pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256


def test_kyungwoon_db_rows_are_locked_to_official_source_hashes():
    for uid in KYUNGWOON_SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row[key])
            assert payload["official_pdf_sha256"] == EXPECTED_PDF_SHA256
            assert payload["official_text_sha256"] == EXPECTED_TEXT_SHA256


def test_kyungwoon_current_names_and_regional_eligibility_match_official_guide():
    expected_tracks = {
        "40": "교과일반전형",
        "41": "실기",
        "42": "지역인재전형",
    }
    for uid, track in expected_tracks.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        school_info = _json(row["school_info_json"])
        assert row["department"] == "스포츠지도재활학부"
        assert row["admission_track"] == track
        assert raw["학과명"] == "스포츠지도재활학부"
        assert raw["전형명"] == track
        assert school_info["department_current"] == "스포츠지도재활학부"
        assert school_info["admission_track_current"] == track
        assert school_info["department_rename"]["department_2027"] == "스포츠지도재활학부"
        assert school_info["department_rename"]["admission_track_2027"] == track

    regional = _row(42)
    raw = _json(regional["raw_json"])
    eligibility = _json(regional["eligibility_json"])
    assert raw["검정고시"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["normalized"]["검정고시"] is False


def test_kyungwoon_student_record_components_match_official_guide():
    for uid in (40, 42):
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        attendance_logic = _json(row["attendance_logic_json"])

        assert raw["2단계내신"] == "100"
        assert raw["내신교과"] == "90"
        assert raw["내신출결"] == "10"
        assert score_logic["stage_weights"]["stage2_record"] == "100"
        assert score_logic["record_score_components"]["course_full_score"] == "540.0"
        assert score_logic["record_score_components"]["attendance_full_score"] == "60.0"
        assert score_logic["formula_key"] == "KYUNGWOON_2027_STUDENT_RECORD540_ATTENDANCE60"
        assert score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
        assert attendance_logic["attendance_full_score"] == "60.0"


def test_kyungwoon_practical_keeps_course_attendance_and_practical_separate():
    row = _row(41)
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])

    assert raw["2단계내신"] == "30"
    assert raw["2단계실기"] == "70"
    assert raw["내신교과"] == "90"
    assert raw["내신출결"] == "10"
    assert raw["실기만점"] == "420"
    assert score_logic["record_score_components"]["course_full_score"] == "162.0"
    assert score_logic["record_score_components"]["attendance_full_score"] == "18.0"
    assert score_logic["formula_key"] == "KYUNGWOON_2027_PRACTICAL_RECORD162_ATTENDANCE18_PRACTICAL420"
    assert score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert attendance_logic["attendance_full_score"] == "18.0"
    assert attendance_logic["attendance_field"] == "unexcused_absence_days"


def test_kyungwoon_practical_full_score():
    result = calculate(_row(41), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 180.0
    assert result.record_full_score == 180.0
    assert result.practical_full_score == 420.0
    assert result.full_practical_total == 600.0
    assert result.formula_key == "KYUNGWOON_2027_PRACTICAL_RECORD162_ATTENDANCE18_PRACTICAL420"


def test_kyungwoon_course_general_and_regional_are_quantitative():
    general = calculate(_row(40), _perfect_subjects(), {})
    regional = calculate(_row(42), _perfect_subjects(), {})
    assert general.status == "ready"
    assert regional.status == "ready"
    assert general.record_score == 600.0
    assert regional.record_score == 600.0
    assert general.formula_key == "KYUNGWOON_2027_STUDENT_RECORD540_ATTENDANCE60"


def test_kyungwoon_uses_grade_sum_formula_and_attendance_absence_only():
    result = calculate(_row(41), _perfect_subjects(), {"unexcused_absence_days": 2, "unexcused_late": 9})
    assert result.status == "ready"
    assert result.record_score == 179.4
    assert result.full_practical_total == 599.4


def test_kyungwoon_missing_subjects_are_filled_grade9():
    result = calculate(_row(40), [Subject(1, 1, "국어", "국어")], {})
    assert result.status == "ready"
    assert result.record_score == 408.0
    filler_count = sum(1 for item in result.selected_subjects if item.get("source") == "official_missing_subject_grade9")
    assert filler_count == 8


def test_kyungwoon_limits_career_subjects_per_official_group_caps():
    result = calculate(_row(40), _career_subjects_exceeding_core_limit(), {})

    assert result.status == "ready"
    assert result.record_score == 528.0
    selected_core_careers = [
        item for item in result.selected_subjects
        if item["category"] in {"국어", "영어", "수학"} and item.get("source") == "career_achievement"
    ]
    assert len(selected_core_careers) == 3


def test_kyungwoon_practical_event_scores_and_school_violence():
    result = calculate(_row(41), _perfect_subjects(), {"practical_event_scores": [210, 203], "school_violence_measure": 4})
    assert result.status == "ready"
    assert result.full_practical_total == 588.0


if __name__ == "__main__":
    for test in [
        test_kyungwoon_official_sources_are_locked,
        test_kyungwoon_db_rows_are_locked_to_official_source_hashes,
        test_kyungwoon_current_names_and_regional_eligibility_match_official_guide,
        test_kyungwoon_practical_full_score,
        test_kyungwoon_course_general_and_regional_are_quantitative,
        test_kyungwoon_uses_grade_sum_formula_and_attendance_absence_only,
        test_kyungwoon_missing_subjects_are_filled_grade9,
        test_kyungwoon_limits_career_subjects_per_official_group_caps,
        test_kyungwoon_practical_event_scores_and_school_violence,
    ]:
        test()
    print("kyungwoon_formula_tests_ok")
