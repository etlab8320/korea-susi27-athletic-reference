from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

PDF_PATH = Path("source_files/pdfs_official/경일대학교/2027_경일대학교_수시모집요강.pdf")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/경일대학교.pdf")
TEXT_PATH = Path("texts/pdfs_official__경일대학교__2027_경일대학교_수시모집요강.txt")
PDF_SHA256 = "40d64f14ecd15d96de466d91cf6cc8c0cd7a24e3443a3d3809e28412f2093a7b"
TEXT_SHA256 = "79b20dc0a400e7a49185c3d0cc9428035c14be351ca7f682e620a997f66ec9a9"
KIU_SOURCE_ROWS = tuple(str(uid) for uid in range(43, 58)) + ("398", "399")


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = None
    achievement: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _row_by_track(department, admission_track):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university='경일대학교'
           and d.department=?
           and d.admission_track=?
    """
    row = con.execute(query, (department, admission_track)).fetchone()
    return dict(row) if row else None


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(value):
    return json.loads(value or "{}")


def _perfect_subjects():
    groups = ["국어", "영어", "수학", "사회", "과학"]
    subjects = [
        Subject(1, 1, groups[index % len(groups)], f"일반{index}", 1, 1)
        for index in range(9)
    ]
    subjects.extend(Subject(2, 1, "진로선택", f"진로{index}", 1, None, "A") for index in range(3))
    return subjects


def test_kiu_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == PDF_SHA256
    assert _sha256(FETCHED_PDF_PATH) == PDF_SHA256
    assert _sha256(TEXT_PATH) == TEXT_SHA256


def test_kiu_db_rows_are_locked_to_official_source_hashes():
    for uid in KIU_SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row[key])
            assert payload["official_pdf_sha256"] == PDF_SHA256
            assert payload["official_text_sha256"] == TEXT_SHA256


def test_kiu_general_keeps_record_and_attendance_separate():
    result = calculate(_row(47), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 400.0
    assert result.formula_key == "KIU_2027_RECORD360_ATTENDANCE40"


def test_kiu_interview_uses_separate_interview_component():
    result = calculate(_row(43), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 280.0
    assert result.record_full_score == 280.0
    assert result.practical_full_score == 120.0
    assert result.full_practical_total == 400.0


def test_kiu_practical_and_attendance_bands():
    result = calculate(_row(44), _perfect_subjects(), {"unexcused_absence_days": 4})
    assert result.status == "ready"
    assert result.record_score == 118.8
    assert result.record_full_score == 120.0
    assert result.practical_full_score == 280.0
    assert result.full_practical_total == 398.8


def test_kiu_competition_component_defaults_to_full():
    result = calculate(_row(53), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 80.0
    assert result.practical_full_score == 320.0
    assert result.full_practical_total == 400.0


def test_kiu_sports_guidance_competition_row_exists_and_calculates():
    row = _row_by_track("스포츠지도학과", "경기실적")
    assert row is not None
    assert row["quota"] == "15"

    result = calculate(row, _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "KIU_2027_RECORD72_ATTENDANCE8_COMPETITION320"
    assert result.record_score == 80.0
    assert result.practical_full_score == 320.0
    assert result.full_practical_total == 400.0


def test_kiu_sports_industry_competition_row_exists_and_calculates():
    row = _row(398)
    assert row["department"] == "스포츠산업학과"
    assert row["admission_track"] == "경기실적"
    assert row["quota"] == "8"

    result = calculate(row, _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "KIU_2027_RECORD72_ATTENDANCE8_COMPETITION320"
    assert result.record_score == 80.0
    assert result.practical_full_score == 320.0
    assert result.full_practical_total == 400.0


def test_kiu_career_missing_subjects_are_c_grade():
    subjects = _perfect_subjects()[:9]
    result = calculate(_row(47), subjects, {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 1.5
    assert result.record_score == 400.0
    assert any(item["source"] == "missing_career_subject_c_grade" for item in result.selected_subjects)


def test_kiu_blocks_when_regular_subjects_are_insufficient():
    result = calculate(_row(47), _perfect_subjects()[:8], {})
    assert result.status == "kiu_transcript_detail_unavailable"
    assert result.record_score is None


def test_kiu_student_record_comprehensive_is_not_quantitative():
    result = calculate(_row(45), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "KIU_2027_NON_CALCULATION_STUDENT_RECORD_COMPREHENSIVE"


def test_kiu_current_db_matches_official_row_contracts():
    expected = {
        ("스포츠복지학과", "면접"): ("12", "63", "7", "30", "0", "28", []),
        ("스포츠복지학과", "실기"): ("15", "27", "3", "", "70", "12", ["60m Z자 달리기", "제자리멀리뛰기", "메디신볼던지기"]),
        ("스포츠복지학과", "학생부종합"): ("13", "0", "", "", "0", "0", []),
        ("스포츠과학부 스포츠융합학과", "경기실적"): ("13", "18", "2", "", "0", "8", ["경기실적"]),
        ("스포츠과학부 스포츠융합학과", "일반"): ("12", "90", "10", "", "0", "40", []),
        ("스포츠재활의학과", "실기"): ("17", "27", "3", "", "70", "12", ["제자리멀리뛰기", "메디신볼던지기"]),
        ("스포츠재활의학과", "일반"): ("18", "90", "10", "", "0", "40", []),
        ("스포츠재활의학과", "지역인재교과"): ("7", "90", "10", "", "0", "40", []),
        ("스포츠지도학과", "면접"): ("10", "63", "7", "30", "0", "28", []),
        ("스포츠지도학과", "일반"): ("10", "90", "10", "", "0", "40", []),
        ("스포츠지도학과", "경기실적"): ("15", "18", "2", "", "0", "8", ["경기실적"]),
        ("축구학과", "경기실적"): ("15", "18", "2", "", "0", "8", ["경기실적"]),
        ("축구학과", "면접"): ("15", "63", "7", "30", "0", "28", []),
        ("태권도학과", "경기실적"): ("9", "18", "2", "", "0", "8", ["경기실적"]),
        ("태권도학과", "면접"): ("13", "63", "7", "30", "0", "28", []),
        ("스포츠산업학과", "실기"): ("6", "27", "3", "", "70", "12", ["주짓수 기본 기술", "기초 체력 테스트"]),
        ("스포츠산업학과", "경기실적"): ("8", "18", "2", "", "0", "8", ["경기실적"]),
    }
    for (department, track), contract in expected.items():
        row = _row_by_track(department, track)
        assert row is not None
        quota, record, attendance, interview, practical, attendance_full, events = contract
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        school_info = _json(row["school_info_json"])
        attendance_logic = _json(row["attendance_logic_json"])
        practical_logic = _json(row["practical_events_json"])
        stage = score_logic["stage_weights"]
        assert raw["학과명"] == department
        assert school_info["department_current"] == department
        assert school_info["department_rename"]["department_2027"] == department
        assert raw["정원"] == quota
        assert raw["2단계내신"] == record if record != "0" else raw["2단계내신"] == ""
        assert raw.get("2단계출결", "") == attendance
        assert raw["2단계면접"] == interview
        assert raw["2단계실기"] == practical if practical != "0" else raw["2단계실기"] in ("", "0")
        assert stage["stage2_record"] == record
        assert stage.get("stage2_attendance", "") == attendance
        assert stage["stage2_interview"] == interview
        assert stage["stage2_practical"] == practical
        assert score_logic["formula_key"] == score_logic["official_formula_key"]
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert attendance_logic["attendance_full_score"] == attendance_full
        assert attendance_logic["calculation_status"] in ("separate_attendance_component", "no_separate_attendance_component")
        assert [event["name"] for event in practical_logic.get("events", [])] == events
    sports_industry = _json(_row_by_track("스포츠산업학과", "실기")["practical_events_json"])
    assert sports_industry["selection_rule"] == "주짓수 기본 기술, 기초 체력 테스트 중 택1"


if __name__ == "__main__":
    for test in [
        test_kiu_official_source_hashes_are_locked,
        test_kiu_db_rows_are_locked_to_official_source_hashes,
        test_kiu_general_keeps_record_and_attendance_separate,
        test_kiu_interview_uses_separate_interview_component,
        test_kiu_practical_and_attendance_bands,
        test_kiu_competition_component_defaults_to_full,
        test_kiu_sports_guidance_competition_row_exists_and_calculates,
        test_kiu_sports_industry_competition_row_exists_and_calculates,
        test_kiu_career_missing_subjects_are_c_grade,
        test_kiu_blocks_when_regular_subjects_are_insufficient,
        test_kiu_student_record_comprehensive_is_not_quantitative,
        test_kiu_current_db_matches_official_row_contracts,
    ]:
        test()
    print("kiu_formula_tests_ok")
