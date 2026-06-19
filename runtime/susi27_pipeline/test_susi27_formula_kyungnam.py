from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/경남대학교/2027_경남대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__경남대학교__2027_경남대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/경남대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/경남대학교.txt")
OFFICIAL_PDF_SHA256 = "1854684e5928b7a0ef087a0c08b538f384eee085f90a606e2a11f29e9aae784f"
OFFICIAL_TEXT_SHA256 = "6e63ccde4eae0b048e6de10d0ab4b472f6893fa82218587a50285b174de359cf"
SOURCE_ROWS = ["17", "18", "19", "20", "21"]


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
               c.normalization_status_json, c.department_rename_json,
               c.eligibility_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row[key])


def _perfect_subjects():
    groups = ["국어", "수학", "영어", "사회", "한국사", "과학"]
    subjects = [
        Subject(1 + index // 6, 1 if index >= 12 else 1 + index % 2, groups[index % len(groups)], f"일반{index}", 1, 1)
        for index in range(8)
    ]
    subjects.extend([
        Subject(2, 1, "국어", "진로A1", 1, None, "A"),
        Subject(2, 2, "영어", "진로A2", 1, None, "A"),
    ])
    return subjects


def test_kyungnam_general_is_record1000_with_attendance_component():
    row = _row(17)
    score_logic = _json(row, "score_logic_json")
    assert score_logic["formula_key"] == "KYUNGNAM_2027_OFFICIAL_RECORD_INTERVIEW_PRACTICAL"

    result = calculate(row, _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.formula_key == "KYUNGNAM_2027_OFFICIAL_RECORD_INTERVIEW_PRACTICAL"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_kyungnam_general_attendance_formula_uses_min_max_linear_scale():
    result = calculate(_row(17), _perfect_subjects(), {"unexcused_absence_days": 15})
    assert result.record_score == 990.0
    assert result.full_practical_total == 990.0


def test_kyungnam_interview_track_stage2_is_record600_interview400():
    result = calculate(_row(18), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 1000.0


def test_kyungnam_physical_education_is_record600_practical400():
    result = calculate(_row(21), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 1000.0


def test_kyungnam_physical_education_attendance_and_practical_scores():
    result = calculate(_row(21), _perfect_subjects(), {"unexcused_absence_days": 15, "practical_score": 384})
    assert result.record_score == 588.0
    assert result.full_practical_total == 972.0


def test_kyungnam_student_comprehensive_is_non_calculation():
    result = calculate(_row(20), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "KYUNGNAM_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
    assert result.record_score is None


def test_kyungnam_school_violence_deduction_uses_official_bands():
    result = calculate(_row(17), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.full_practical_total == 980.0


def test_kyungnam_current_sources_match_fetched_official_files():
    pairs = [
        (
            PDF_PATH,
            FETCHED_PDF_PATH,
            OFFICIAL_PDF_SHA256,
        ),
        (
            TEXT_PATH,
            FETCHED_TEXT_PATH,
            OFFICIAL_TEXT_SHA256,
        ),
    ]
    for active_path, fetched_path, expected_sha in pairs:
        active = active_path.read_bytes()
        fetched = fetched_path.read_bytes()
        assert active == fetched
        assert hashlib.sha256(active).hexdigest() == expected_sha


def test_kyungnam_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        school_info = _json(row, "school_info_json")
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_kyungnam_current_db_matches_official_names_and_eligibility():
    expected = {
        17: ("스포츠과학부 스포츠재활학전공", "O"),
        18: ("스포츠과학부 스포츠재활학전공", "O"),
        19: ("스포츠과학부 스포츠재활학전공", "X"),
        20: ("스포츠과학부 스포츠재활학전공", "O"),
        21: ("체육교육과", "X"),
    }
    for uid, (department, qualification_exam) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        rename = _json(row, "department_rename_json")
        school_info = _json(row, "school_info_json")
        eligibility = _json(row, "eligibility_json")
        assert row["department"] == department
        assert raw["학과명"] == department
        assert rename["current_name"] == department
        assert rename["department_2027"] == department
        assert rename["normalized_name"] == department
        assert school_info["department_current"] == department
        assert school_info["department_rename"]["current_name"] == department
        assert school_info["department_rename"]["department_2027"] == department
        assert school_info["department_rename"]["normalized_name"] == department
        assert raw["검정고시"] == qualification_exam
        assert eligibility["qualification_exam"] == qualification_exam
        assert eligibility["normalized"]["검정고시"] is (qualification_exam == "O")


def test_kyungnam_student_comprehensive_metadata_is_qualitative_only():
    row = _row(20)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    attendance_logic = _json(row, "attendance_logic_json")
    calculation_test = _json(row, "calculation_test_json")
    assert raw["전형명"] == "학생부종합"
    assert raw["검정고시"] == "O"
    assert score_logic["formula_key"] == "KYUNGNAM_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
    assert score_logic["calculation_components"] == [
        {"component": "document_review", "weight_percent": "100"}
    ]
    assert attendance_logic["attendance_weight_percent"] == "0"
    assert attendance_logic["calculation_status"] == "no_separate_quantitative_attendance_component"
    assert calculation_test["status"] == "non_calculation_track"


def test_kyungnam_physical_education_metadata_matches_official_formula():
    row = _row(21)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    attendance_logic = _json(row, "attendance_logic_json")
    practical_events = _json(row, "practical_events_json")
    calculation_test = _json(row, "calculation_test_json")

    assert raw["검정고시"] == "X"
    assert raw["2단계내신"] == "60"
    assert raw["2단계실기"] == "40"
    assert raw["실기1감점수"] == "4"
    assert raw["실기만점"] == "400"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
        "540",
        "531.36",
        "516.24",
        "490.32",
        "453.6",
        "410.4",
        "373.68",
        "347.76",
        "324",
    ]
    assert score_logic["grade_points"] == {
        "1": "540.0",
        "2": "531.36",
        "3": "516.24",
        "4": "490.32",
        "5": "453.6",
        "6": "410.4",
        "7": "373.68",
        "8": "347.76",
        "9": "324.0",
    }
    assert score_logic["official_min_max"] == {
        "attendance_full": 60,
        "attendance_min": 36,
        "course_full": 540,
        "course_min": 324,
        "practical_full": 400,
        "practical_min": 240,
        "total_full": 1000,
        "total_min": 600,
    }
    assert attendance_logic["attendance_full_score"] == "60"
    assert attendance_logic["attendance_min_score"] == "36"
    assert [event["name"] for event in practical_events["events"]] == [
        "100m 달리기",
        "공던지기",
        "지그재그런",
        "제자리멀리뛰기",
    ]
    assert calculation_test["plugin_record_score"] == 600.0
    assert calculation_test["plugin_full_practical_total"] == 1000.0


if __name__ == "__main__":
    for test in [
        test_kyungnam_general_is_record1000_with_attendance_component,
        test_kyungnam_general_attendance_formula_uses_min_max_linear_scale,
        test_kyungnam_interview_track_stage2_is_record600_interview400,
        test_kyungnam_physical_education_is_record600_practical400,
        test_kyungnam_physical_education_attendance_and_practical_scores,
        test_kyungnam_student_comprehensive_is_non_calculation,
        test_kyungnam_school_violence_deduction_uses_official_bands,
        test_kyungnam_current_sources_match_fetched_official_files,
        test_kyungnam_top_level_official_source_hashes_are_synced,
        test_kyungnam_current_db_matches_official_names_and_eligibility,
        test_kyungnam_student_comprehensive_metadata_is_qualitative_only,
        test_kyungnam_physical_education_metadata_matches_official_formula,
    ]:
        test()
    print("kyungnam_formula_tests_ok")
