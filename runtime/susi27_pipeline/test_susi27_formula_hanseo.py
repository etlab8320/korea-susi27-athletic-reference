from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "dbca6ee69ae4b7c2f177e5fe267b0c12e4bce220339a3762ee3a9e07ecc1354a"
OFFICIAL_TEXT_SHA = "a892c12dab6ff7a62a97f489d9a5fd2ea0455f8099255d71158476bd22b38314"
SOURCE_ROWS = (384, 385)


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
               c.normalization_status_json, c.school_info_json,
               c.admission_meta_json, c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _perfect_transcript():
    rows = []
    for group in ["국어", "영어", "수학", "사회"]:
        rows.append(Subject(1, 1, group, f"{group}1", 1, 1))
        rows.append(Subject(1, 2, group, f"{group}2", 1, 1))
    rows.append(Subject(2, 1, "국어", "진로국어", 1, None, "A"))
    rows.append(Subject(2, 2, "영어", "진로영어", 1, None, "A"))
    return rows


def _semester_limit_transcript():
    rows = []
    for group in ["국어", "영어", "수학"]:
        rows.append(Subject(1, 1, group, f"{group}1", 1, 1))
        rows.append(Subject(1, 2, group, f"{group}2", 1, 1))
    rows.extend([
        Subject(1, 1, "사회", "사회고점", 1, 1),
        Subject(3, 1, "사회", "재학생반영저점", 1, 9),
        Subject(3, 2, "사회", "졸업자3-2고점", 1, 1),
        Subject(2, 1, "국어", "진로국어", 1, None, "A"),
        Subject(2, 2, "영어", "진로영어", 1, None, "A"),
    ])
    return rows


def test_hanseo_active_text_is_official_fetch_text():
    active = Path("texts/pdfs_official__한서대학교__2027_한서대학교_수시모집요강.txt")
    fetched = Path("verify_27_audit/fetched_pdfs/한서대학교.txt")
    active_hash = hashlib.sha256(active.read_bytes()).hexdigest()
    fetched_hash = hashlib.sha256(fetched.read_bytes()).hexdigest()
    active_pdf = Path("source_files/pdfs_official/한서대학교/2027_한서대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/한서대학교.pdf")
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert hashlib.sha256(fetched_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert active_hash == OFFICIAL_TEXT_SHA
    assert fetched_hash == OFFICIAL_TEXT_SHA


def test_hanseo_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row["score_logic_json"])
        attendance_logic = _json(row["attendance_logic_json"])
        practical = _json(row["practical_events_json"])
        school_info = _json(row["school_info_json"])

        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA
        assert attendance_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert attendance_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA
        assert practical["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert practical["official_text_sha256"] == OFFICIAL_TEXT_SHA
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_hanseo_leisure_full_score():
    result = calculate(_row(385), _perfect_transcript(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 100.0
    assert result.record_full_score == 100.0
    assert result.practical_full_score == 900.0
    assert result.full_practical_total == 1000.0


def test_hanseo_leisure_attendance_band():
    result = calculate(_row(385), _perfect_transcript(), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 99.4
    assert result.full_practical_total == 999.4


def test_hanseo_leisure_current_student_excludes_grade3_semester2():
    result = calculate(_row(385), _semester_limit_transcript(), {"unexcused_absence_days": 0})

    selected = {item["subject"] for item in result.selected_subjects if item.get("category") == "사회과학"}
    assert "졸업자3-2고점" not in selected
    assert "재학생반영저점" in selected


def test_hanseo_leisure_graduate_includes_grade3_semester2():
    result = calculate(
        _row(385),
        _semester_limit_transcript(),
        {"unexcused_absence_days": 0, "is_graduate": True},
    )

    selected = {item["subject"] for item in result.selected_subjects if item.get("category") == "사회과학"}
    assert "졸업자3-2고점" in selected
    assert "재학생반영저점" not in selected


def test_hanseo_security_uses_practical_score_to_convert_record_score():
    result = calculate(_row(384), _perfect_transcript(), {"practical_score": 500, "interview_score": 300})
    assert result.status == "ready"
    assert result.formula_key == "HANSEO_2027_SECURITY_RECORD_BY_PRACTICAL500_INTERVIEW300"
    assert result.record_score == 190.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 500.0
    assert result.full_practical_total == 990.0


def test_hanseo_security_scales_practical500_to_official_600_table():
    result = calculate(_row(384), _perfect_transcript(), {"practical_score": 380, "interview_score": 260})
    assert result.status == "ready"
    assert result.record_score == 160.0
    assert result.practical_full_score == 380.0
    assert result.full_practical_total == 800.0


def test_hanseo_security_defaults_to_full_practical_for_smoke_path():
    result = calculate(_row(384), _perfect_transcript(), {})
    assert result.status == "ready"
    assert result.record_score == 190.0
    assert result.full_practical_total == 990.0


def test_hanseo_leisure_db_keeps_course_and_attendance_separate():
    row = _row(385)
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    practical = _json(row["practical_events_json"])
    admission = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    assert raw["정원"] == "40"
    assert raw["2단계내신"] == "10"
    assert raw["2단계실기"] == "90"
    assert raw["내신교과"] == "90"
    assert raw["내신출결"] == "10"
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["grade_points"] == {
        "1": "90.0",
        "2": "87.3",
        "3": "81.225",
        "4": "73.125",
        "5": "67.05",
        "6": "60.975",
        "7": "54.9",
        "8": "48.825",
        "9": "45.0",
    }
    assert attendance_logic["score_table"] == {
        "0~0": "10",
        "1~4": "9.8",
        "5~8": "9.4",
        "9~11": "9",
        "12~15": "8",
        "16~19": "6",
        "20+": "5",
    }
    assert practical["practical_full_score"] == "900"
    assert practical["first_deduction"] == "10"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_hanseo_security_db_marks_practical_based_record_formula():
    row = _row(384)
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    calc_test = _json(row["calculation_test_json"])
    practical = _json(row["practical_events_json"])
    assert raw["정원"] == "30"
    assert raw["2단계내신"] == "20"
    assert raw["2단계실기"] == "50"
    assert raw["2단계면접"] == "30"
    assert raw["내신교과"] == "90"
    assert raw["내신출결"] == "10"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
    assert score_logic["calculation_scope"] == "practical_based_record"
    assert score_logic["grade_points"] == {}
    assert score_logic["record_score_basis"] == "practical_score_conversion_table_600_to_record100_times2"
    assert attendance_logic["calculation_status"] == "plugin_ready_with_practical_score_input"
    assert practical["practical_full_score"] == "500"
    assert practical["first_deduction"] == "20"
    assert calc_test["status"] == "ready"
    assert calc_test["sample_output"]["record_score"] == "190"


if __name__ == "__main__":
    for test in [
        test_hanseo_active_text_is_official_fetch_text,
        test_hanseo_db_rows_are_locked_to_official_source_hashes,
        test_hanseo_leisure_full_score,
        test_hanseo_leisure_attendance_band,
        test_hanseo_security_uses_practical_score_to_convert_record_score,
        test_hanseo_security_scales_practical500_to_official_600_table,
        test_hanseo_security_defaults_to_full_practical_for_smoke_path,
        test_hanseo_leisure_db_keeps_course_and_attendance_separate,
        test_hanseo_security_db_marks_practical_based_record_formula,
    ]:
        test()
    print("hanseo_formula_tests_ok")
