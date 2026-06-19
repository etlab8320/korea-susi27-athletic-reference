from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "1c88dcaeae8de4f274f1874b5ef0ec6e3fb517e7a58000c22b1d4f9507646b47"
OFFICIAL_TEXT_SHA = "d324015ca6711638560bcb40c6c88ecedd9a494c55c4a6a31d9ca90060445b3d"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row():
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
         where d.university_id='105'
    """
    return dict(con.execute(query).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _subjects(grades, category="국어"):
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    return [
        Subject(terms[index % len(terms)][0], terms[index % len(terms)][1], category, f"과목{index}", 1, grade)
        for index, grade in enumerate(grades)
    ]


def test_geukdong_active_sources_match_official_fetch():
    active_pdf = Path("source_files/pdfs_official/극동대학교/2027_극동대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/극동대학교.pdf")
    active_text = Path("texts/pdfs_official__극동대학교__2027_극동대학교_수시모집요강.txt")
    fetched_text = Path("verify_27_audit/fetched_pdfs/극동대학교.txt")
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert hashlib.sha256(fetched_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA
    assert hashlib.sha256(fetched_text.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA


def test_geukdong_db_row_is_locked_to_official_source_hashes():
    row = _row()
    score_logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    practical = _json(row["practical_events_json"])
    school_info = _json(row["school_info_json"])

    assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA
    assert score_logic["official_ocr_text_sha256"] == OFFICIAL_TEXT_SHA
    assert attendance_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA
    assert attendance_logic["official_ocr_text_sha256"] == OFFICIAL_TEXT_SHA
    assert practical["official_ocr_text_sha256"] == OFFICIAL_TEXT_SHA
    assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA
    assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_geukdong_perfect_record_and_attendance_are_separate():
    result = calculate(_row(), _subjects([1] * 8), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0


def test_geukdong_attendance_bands_use_absence_days_only():
    result = calculate(_row(), _subjects([1] * 8), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 384.0
    assert result.full_practical_total == 984.0


def test_geukdong_missing_subjects_are_zero_before_conversion():
    result = calculate(_row(), _subjects([1] * 7), {})
    assert result.status == "ready"
    assert result.record_score == 376.0
    assert result.full_practical_total == 976.0
    assert any(item["source"] == "missing_subject_zero" for item in result.selected_subjects[:8])


def test_geukdong_professional_course_one_is_reflected_but_other_etc_is_not():
    transcript = _subjects([2] * 8, "기술·가정")
    transcript.append(Subject(1, 1, "전문교과1", "전문과목", 5, 1))
    result = calculate(_row(), transcript, {})
    assert result.status == "ready"
    assert result.selected_subjects[0]["category"] == "전문교과1"
    assert all(item["category"] != "기타" for item in result.selected_subjects[:8])


def test_geukdong_current_db_matches_official_400_600_metadata():
    row = _row()
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    practical = _json(row["practical_events_json"])
    calc_test = _json(row["calculation_test_json"])
    meta = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    assert raw["정원"] == "22"
    assert raw["수능최저"] == "X"
    assert raw["최저기준"] == "없음"
    assert raw["2단계내신"] == "40"
    assert raw["2단계실기"] == "60"
    assert raw["내신교과"] == "90"
    assert raw["내신출결"] == "10"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
        "360",
        "344",
        "328",
        "312",
        "296",
        "280",
        "264",
        "248",
        "232",
    ]
    assert score_logic["stage_weights"]["stage2_record"] == "40"
    assert score_logic["stage_weights"]["stage2_practical"] == "60"
    assert score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert score_logic["grade_points"]["9"] == 224.0
    assert score_logic["grade_point_bands"][-1] == {"converted_score": "224", "grade": "9", "sum_score": "0~9"}
    assert meta["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert eligibility["has_minimum"] == "X"
    assert eligibility["minimum_csat"] == "없음"
    assert attendance_logic["attendance_full_score"] == "40"
    assert attendance_logic["score_table"] == {
        "0~2": "40",
        "3~6": "32",
        "7~15": "24",
        "16~30": "16",
        "31+": "8",
    }
    assert [event["name"] for event in practical["events"]] == ["배근력", "제자리 멀리뛰기", "메디신볼 던지기"]
    assert practical["practical_full_score"] == "600"
    assert practical["practical_weight_percent"] == "60"
    assert calc_test["status"] == "passed"
    assert calc_test["plugin_formula_key"] == "GEUKDONG_2027_SPORTS_REHAB_GENERAL_RECORD400_PRACTICAL600"


if __name__ == "__main__":
    for test in [
        test_geukdong_active_sources_match_official_fetch,
        test_geukdong_db_row_is_locked_to_official_source_hashes,
        test_geukdong_perfect_record_and_attendance_are_separate,
        test_geukdong_attendance_bands_use_absence_days_only,
        test_geukdong_missing_subjects_are_zero_before_conversion,
        test_geukdong_professional_course_one_is_reflected_but_other_etc_is_not,
        test_geukdong_current_db_matches_official_400_600_metadata,
    ]:
        test()
    print("geukdong_formula_tests_ok")
