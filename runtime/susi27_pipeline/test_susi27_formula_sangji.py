from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "057be4622bf61da8f53b26e2afc0a050e5826ad54cbdf5e574f2cd74f66b7241"
OFFICIAL_TEXT_SHA256 = "79665ce93f1310c5603ad783e3a4dec9d00297c635ba9edf226aa3c3592853f6"
OFFICIAL_PDF_REL_PATH = "source_files/pdfs_official/상지대학교/2027_상지대학교_수시모집요강.pdf"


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
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_regular_subjects():
    subjects = []
    semesters = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    for index, (grade, semester) in enumerate(semesters):
        subjects.append(Subject(grade, semester, "국어", f"국어{index}", 3, 1))
        subjects.append(Subject(grade, semester, "영어", f"영어{index}", 3, 1))
    return subjects


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def test_sangji_active_source_matches_official_fetch():
    source_pdf = Path("source_files/pdfs_official/상지대학교/2027_상지대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/상지대학교.pdf")
    source_text = Path("texts/pdfs_official__상지대학교__2027_상지대학교_수시모집요강.txt")
    fetched_text = Path("verify_27_audit/fetched_pdfs/상지대학교.txt")
    assert hashlib.sha256(source_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA256
    assert hashlib.sha256(fetched_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA256
    assert hashlib.sha256(source_text.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA256
    assert hashlib.sha256(fetched_text.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA256


def test_sangji_practical_track_full_score():
    result = calculate(_row(219), _perfect_regular_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SANGJI_2027_PRACTICAL_COURSE300_ATTENDANCE_TOTAL_DEDUCTION_PRACTICAL700"


def test_sangji_career_subjects_count_before_missing_fillers():
    subjects = []
    for index, (grade, semester) in enumerate([(1, 1), (1, 2), (2, 1), (2, 2)]):
        subjects.append(Subject(grade, semester, "국어", f"국어{index}", 1, 2))
        subjects.append(Subject(grade, semester, "영어", f"영어{index}", 1, 2))
    subjects.append(Subject(3, 1, "수학", "수학", 1, 2))
    subjects.extend([
        Subject(2, 1, "과학", "진로A1", 1, None, "A"),
        Subject(2, 2, "사회", "진로A2", 1, None, "A"),
        Subject(3, 1, "수학", "진로A3", 1, None, "A"),
    ])
    result = calculate(_row(219), subjects, {})
    filler_count = sum(1 for item in result.selected_subjects if item.get("category") == "부족과목")
    assert filler_count == 0
    assert result.reflected_average_grade == 1.75
    assert result.record_score == 288.75


def test_sangji_missing_subjects_use_grade9_one_credit_after_career_selection():
    result = calculate(_row(219), [Subject(1, 1, "국어", "국어", 3, 1)], {})
    filler_count = sum(1 for item in result.selected_subjects if item.get("category") == "부족과목")
    assert filler_count == 9
    assert result.reflected_average_grade == 7.0
    assert result.record_score == 210.0


def test_sangji_practical_average_attendance_and_school_violence_deduct_total():
    attendance = {"practical_event_scores": [700, 630, 560], "unexcused_absence_days": 4, "school_violence_measure": 8}
    result = calculate(_row(219), _perfect_regular_subjects(), attendance)
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.practical_full_score == 630.0
    assert result.full_practical_total == 895.0


def test_sangji_school_violence_measure9_is_ineligible():
    result = calculate(_row(219), _perfect_regular_subjects(), {"school_violence_measure": 9})
    assert result.status == "sangji_school_violence_ineligible"
    assert result.full_practical_total is None


def test_sangji_holistic_tracks_are_not_auto_calculated():
    for uid in (225, 226):
        result = calculate(_row(uid), _perfect_regular_subjects(), {})
        assert result.status == "non_calculation_track"
        assert result.formula_key == "SANGJI_2027_NON_CALCULATION_TRACK"


def test_sangji_current_db_matches_official_practical_track_metadata():
    row = _row(219)
    raw = _json(row, "raw_json")
    logic = _json(row, "score_logic_json")
    practical = _json(row, "practical_events_json")
    school_info = _json(row, "school_info_json")
    assert raw["정원"] == "40"
    assert raw["2단계내신"] == "30"
    assert raw["2단계실기"] == "70"
    assert raw["기타과목반영"] == "X"
    assert raw["내신출결"] == "반영(감점)"
    assert raw["실기만점"] == "700"
    assert raw["실기1감점수"] == "70"
    assert logic["stage_weights"]["stage2_record"] == "30"
    assert logic["stage_weights"]["stage2_practical"] == "70"
    assert logic["grade_points"] == {
        "1": "300.0", "2": "285.0", "3": "270.0", "4": "255.0", "5": "240.0",
        "6": "225.0", "7": "210.0", "8": "195.0", "9": "0.0",
    }
    assert practical["practical_full_score"] == "700"
    assert practical["first_deduction"] == "70"
    assert practical["events"] == [
        {"name": "윗몸 일으키기"},
        {"name": "제자리 멀리뛰기"},
        {"name": "10M 왕복달리기"},
    ]
    assert logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256
    assert school_info["pdf_rel_path"] == OFFICIAL_PDF_REL_PATH


def test_sangji_current_db_matches_official_holistic_tracks():
    rural = _row(225)
    rural_raw = _json(rural, "raw_json")
    rural_logic = _json(rural, "score_logic_json")
    rural_attendance = _json(rural, "attendance_logic_json")
    rural_school_info = _json(rural, "school_info_json")
    rural_eligibility = _json(rural, "eligibility_json")["normalized"]
    assert rural_raw["정원"] == "3"
    assert rural_raw["2단계내신"] == "0"
    assert rural_raw["2단계기타"] == "100"
    assert rural_raw["검정고시"] == "X"
    assert rural_raw["체육고"] == "X"
    assert rural_logic["calculation_scope"] == "non_calculation_track"
    assert rural_logic["stage_weights"]["stage2_record"] == "0"
    assert rural_logic["stage_weights"]["stage2_other"] == "100"
    assert all(value == "" for value in rural_logic["grade_points"].values())
    assert rural_attendance["calculation_status"] == "qualitative_document_evaluation"
    assert rural_attendance["stage_weight_basis"] == {
        "interview": "",
        "other": "100",
        "practical": "0",
        "student_record": "0",
    }
    assert rural_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert rural_school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert rural_eligibility["검정고시"] is False
    assert rural_eligibility["체육고"] is False

    general = _row(226)
    general_raw = _json(general, "raw_json")
    general_logic = _json(general, "score_logic_json")
    general_attendance = _json(general, "attendance_logic_json")
    general_school_info = _json(general, "school_info_json")
    assert general_raw["정원"] == "10"
    assert general_raw["2단계내신"] == "0"
    assert general_raw["2단계기타"] == "100"
    assert general_logic["calculation_scope"] == "non_calculation_track"
    assert general_logic["stage_weights"]["stage2_record"] == "0"
    assert general_logic["stage_weights"]["stage2_other"] == "100"
    assert all(value == "" for value in general_logic["grade_points"].values())
    assert general_attendance["calculation_status"] == "qualitative_document_evaluation"
    assert general_attendance["stage_weight_basis"] == {
        "interview": "",
        "other": "100",
        "practical": "0",
        "student_record": "0",
    }
    assert general_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert general_school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256


def test_sangji_minimum_csat_is_normalized_as_none():
    for uid in (219, 225, 226):
        row = _row(uid)
        raw = _json(row, "raw_json")
        logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


if __name__ == "__main__":
    for test in [
        test_sangji_active_source_matches_official_fetch,
        test_sangji_practical_track_full_score,
        test_sangji_career_subjects_count_before_missing_fillers,
        test_sangji_missing_subjects_use_grade9_one_credit_after_career_selection,
        test_sangji_practical_average_attendance_and_school_violence_deduct_total,
        test_sangji_school_violence_measure9_is_ineligible,
        test_sangji_holistic_tracks_are_not_auto_calculated,
        test_sangji_current_db_matches_official_practical_track_metadata,
        test_sangji_current_db_matches_official_holistic_tracks,
        test_sangji_minimum_csat_is_normalized_as_none,
    ]:
        test()
    print("sangji_formula_tests_ok")
