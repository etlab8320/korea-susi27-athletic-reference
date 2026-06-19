from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "b06c98c8f2159e889ce6fe4954aabaa8e59acfcff9fab0c107ca0a22e4a0132d"
OFFICIAL_TEXT_SHA = "f5166ce6687bd03b6ad7aae3f6e990f04b704d12fd10cda72315ea1f3534b36a"
SOURCE_ROWS = (301, 302, 305, 306, 307, 309, 311, 313)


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
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json,
               c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row[key])


def _perfect_subjects():
    subjects = [
        Subject(1, 1, "국어", "국어1", 8),
        Subject(1, 2, "한문", "한문1", 1),
        Subject(1, 1, "수학", "수학1", 8),
        Subject(1, 2, "영어", "영어1", 8),
        Subject(1, 1, "사회", "사회1", 1),
        Subject(1, 2, "한국사", "한국사1", 1),
        Subject(2, 1, "과학", "과학1", 1),
        Subject(2, 1, "국어", "국어2", 8),
        Subject(2, 1, "수학", "수학2", 8),
        Subject(2, 2, "영어", "영어2", 8),
        Subject(3, 1, "사회", "사회2", 1),
        Subject(3, 1, "과학", "과학2", 1),
        Subject(2, 1, "국어", "진로A1", 1, None, "A"),
        Subject(2, 2, "영어", "진로A2", 1, None, "A"),
    ]
    return subjects


def test_woosong_12_subject_track_uses_course900_attendance100_and_bonuses():
    result = calculate(_row(301), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS"


def test_woosong_interview_track_uses_course720_attendance80_interview200():
    result = calculate(_row(306), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 800.0
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 200.0
    assert result.full_practical_total == 1000.0


def test_woosong_attendance_is_separate_from_course_score():
    result = calculate(_row(301), _perfect_subjects(), {"unexcused_absence_days": 5})
    assert result.status == "ready"
    assert result.record_score == 994.0
    attendance_rows = [item for item in result.selected_subjects if item.get("category") == "출결"]
    assert attendance_rows[0]["point"] == 94.0


def test_woosong_missing_required_subjects_are_filled_as_grade_9():
    result = calculate(_row(306), [Subject(1, 1, "국어", "국어1")], {})
    assert result.status == "ready"
    filler_count = sum(
        1
        for item in result.selected_subjects
        if item.get("source") == "official_missing_subject_filled_as_grade_9"
    )
    assert filler_count == 5


def test_woosong_school_violence_deduction_applies_after_total():
    result = calculate(_row(301), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.full_practical_total == 980.0

    multiple = calculate(_row(301), _perfect_subjects(), {"school_violence_measures": [4, 8]})
    assert multiple.status == "ready"
    assert multiple.full_practical_total == 980.0


def test_woosong_comprehensive_tracks_are_not_quantitative():
    interview_result = calculate(_row(307), _perfect_subjects(), {})
    document_result = calculate(_row(309), _perfect_subjects(), {})
    assert interview_result.status == "non_calculation_track"
    assert document_result.status == "non_calculation_track"
    assert interview_result.formula_key == "WOOSONG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"
    assert document_result.formula_key == "WOOSONG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"


def test_woosong_current_sources_match_fetched_official_files():
    pairs = [
        (
            Path("source_files/pdfs_official/우송대학교/2027_우송대학교_수시모집요강.pdf"),
            Path("verify_27_audit/fetched_pdfs/우송대학교.pdf"),
            OFFICIAL_PDF_SHA,
        ),
        (
            Path("texts/pdfs_official__우송대학교__2027_우송대학교_수시모집요강.txt"),
            Path("verify_27_audit/fetched_pdfs/우송대학교.txt"),
            OFFICIAL_TEXT_SHA,
        ),
    ]
    for active_path, fetched_path, expected_sha in pairs:
        active = active_path.read_bytes()
        fetched = fetched_path.read_bytes()
        assert active == fetched
        assert hashlib.sha256(active).hexdigest() == expected_sha


def test_woosong_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        attendance_logic = _json(row, "attendance_logic_json")
        practical = _json(row, "practical_events_json")
        school_info = _json(row, "school_info_json")

        source_sync = score_logic["codex_woosong_official_2027susi_sync"]
        assert source_sync["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert attendance_logic["codex_woosong_official_2027susi_sync"]["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert practical["codex_woosong_official_2027susi_sync"]["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_woosong_current_db_matches_official_admission_metadata():
    rural = _row(305)
    interview = _row(306)
    document = _row(309)
    recommendation = _row(311)
    regional = _row(313)

    rural_raw = _json(rural, "raw_json")
    rural_eligibility = _json(rural, "eligibility_json")
    assert rural_raw["전형명"] == "농어촌학생"
    assert rural_raw["정원"] == "5"
    assert rural_raw["검정고시"] == "X"
    assert rural_raw["체육고"] == "X"
    assert rural_eligibility["qualification_exam"] == "X"
    assert rural_eligibility["sports_high_school"] == "X"
    assert rural_eligibility["normalized"]["체육고"] is False

    interview_raw = _json(interview, "raw_json")
    assert interview["admission_track"] == "교과면접"
    assert interview_raw["전형명"] == "교과면접"
    assert interview_raw["정원"] == "38"
    assert interview_raw["2단계내신"] == "80"
    assert interview_raw["2단계면접"] == "20"

    document_raw = _json(document, "raw_json")
    assert document_raw["전형명"] == "서류형"
    assert document_raw["정원"] == "4"

    for row in (recommendation, regional):
        raw = _json(row, "raw_json")
        assert raw["1등급점수"] == "840.0"
        assert raw["2등급점수"] == "820.0"
        assert raw["9등급점수"] == "680.0"


def test_woosong_current_db_matches_official_score_metadata():
    for uid in (305, 311, 313):
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        attendance_logic = _json(row, "attendance_logic_json")
        calculation_test = _json(row, "calculation_test_json")

        assert raw["내신교과"] == "90"
        assert raw["내신출결"] == "10"
        assert score_logic["grade_points"]["1"] == "840.0"
        assert score_logic["grade_points"]["9"] == "680.0"
        assert score_logic["official_formula"]["course_formula"] == (
            "900 - (12과목 평균등급 - 1) * 20 - 60 + 가산점"
        )
        assert score_logic["official_formula"]["unit_bonus"].startswith("교과중심/지역인재/자기추천/농어촌학생")
        assert attendance_logic["attendance_full_score"] == "100"
        assert attendance_logic["scoring_rule"].startswith("출결점수 = max(100")
        assert calculation_test["sample_output"]["course_score"] == "900"
        assert calculation_test["sample_output"]["record_score"] == "1000"

    interview = _row(306)
    interview_raw = _json(interview, "raw_json")
    interview_score_logic = _json(interview, "score_logic_json")
    interview_attendance = _json(interview, "attendance_logic_json")
    assert interview_raw["1등급점수"] == "720.0"
    assert interview_score_logic["official_formula"]["course_formula"] == (
        "720 - (6과목 평균등급 - 1) * 20 - 10 + 진로선택 가산점"
    )
    assert interview_attendance["attendance_full_score"] == "80"


def test_woosong_all_target_rows_have_official_formula_key_and_no_csat_minimum():
    expected = {
        301: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
        302: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
        305: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
        306: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
        307: "WOOSONG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION",
        309: "WOOSONG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION",
        311: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
        313: "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS",
    }
    for uid, formula_key in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["formula_key"] == formula_key
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["subject_flags"] == {
            "과학": "O",
            "국어": "O",
            "기타": "X",
            "사회": "O",
            "수학": "O",
            "영어": "O",
            "한국사": "O",
        }


if __name__ == "__main__":
    for test in [
        test_woosong_12_subject_track_uses_course900_attendance100_and_bonuses,
        test_woosong_interview_track_uses_course720_attendance80_interview200,
        test_woosong_attendance_is_separate_from_course_score,
        test_woosong_missing_required_subjects_are_filled_as_grade_9,
        test_woosong_school_violence_deduction_applies_after_total,
        test_woosong_comprehensive_tracks_are_not_quantitative,
        test_woosong_current_sources_match_fetched_official_files,
        test_woosong_db_rows_are_locked_to_official_source_hashes,
        test_woosong_current_db_matches_official_admission_metadata,
        test_woosong_current_db_matches_official_score_metadata,
    ]:
        test()
    print("woosong_formula_tests_ok")
