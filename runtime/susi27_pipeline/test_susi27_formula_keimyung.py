from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/계명대학교/2027_계명대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__계명대학교__2027_계명대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/계명대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/계명대학교.txt")
OFFICIAL_PDF_SHA256 = "15ef5737aa12f7332694f05827243b887694d2e91b5a9649b938c5d2a03c6193"
OFFICIAL_TEXT_SHA256 = "e748b1b369e864f19c21628fe5e222d10d6e597f685599742a43769822c5e559"
SOURCE_ROWS = [str(uid) for uid in range(74, 92)]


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
               c.eligibility_json, c.school_info_json,
               c.admission_meta_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _transcript():
    rows = []
    for grade, semester in [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]:
        rows.append(Subject(grade, semester, "국어", f"국어{grade}{semester}", 1, 1))
        rows.append(Subject(grade, semester, "영어", f"영어{grade}{semester}", 1, 1))
        rows.append(Subject(grade, semester, "사회", f"사회{grade}{semester}", 1, 1))
    rows.extend([
        Subject(1, 1, "국어", "진로국어", 3, None, "A"),
        Subject(2, 1, "영어", "진로영어", 3, None, "A"),
        Subject(3, 1, "사회", "진로사회", 3, None, "A"),
    ])
    return rows


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_keimyung_official_pdf_hash_is_locked():
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256


def test_keimyung_official_text_hash_is_locked():
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_keimyung_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        school_info = _json(row, "school_info_json")

        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_keimyung_formula_keys_and_minimum_csat_match_official_guide():
    expected_minimum = {
        77: {"has_minimum": "O", "detail": "상위 2개영역 합 10 이내"},
        78: {"has_minimum": "O", "detail": "상위 2개영역 합 10 이내"},
        81: {"has_minimum": "O", "detail": "상위 2개영역 합 12 이내"},
        84: {"has_minimum": "O", "detail": "상위 2개영역 합 10 이내"},
        85: {"has_minimum": "O", "detail": "상위 2개영역 합 10 이내"},
    }
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        expected_key = (
            "KEIMYUNG_2027_NON_CALCULATION_TRACK"
            if uid in {"74", "76", "80", "82", "83", "86", "87", "88", "89", "91"}
            else "KEIMYUNG_2027_OFFICIAL_RECORD_ATTENDANCE_CAREER"
        )
        assert score_logic["formula_key"] == expected_key
        assert score_logic["minimum_csat"] == expected_minimum.get(int(uid), {"has_minimum": "X", "detail": "없음"})


def test_keimyung_regional_career_attendance_full_score():
    result = calculate(_row(78), _transcript(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 100.0
    assert result.record_full_score == 100.0
    assert result.full_practical_total == 100.0


def test_keimyung_regional_attendance_deduction():
    result = calculate(_row(85), _transcript(), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 93.0
    assert result.full_practical_total == 93.0


def test_keimyung_arts_track_preserves_practical_split():
    result = calculate(_row(90), _transcript(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 20.0
    assert result.record_full_score == 20.0
    assert result.practical_full_score == 80.0
    assert result.full_practical_total == 100.0


def test_keimyung_interview_stage_scales_record_to_70():
    result = calculate(_row(81), _transcript(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 70.0
    assert result.record_full_score == 70.0
    assert result.full_practical_total == 100.0


def test_keimyung_holistic_tracks_do_not_calculate():
    result = calculate(_row(80), _transcript(), {})
    assert result.status == "non_calculation_track"
    assert result.record_score is None


def test_keimyung_current_db_matches_official_interview_and_regional_rows():
    interview = _row(81)
    interview_raw = _json(interview, "raw_json")
    interview_logic = _json(interview, "score_logic_json")
    assert interview_raw["정원"] == "7"
    assert interview_raw["1단계배수"] == "20"
    assert interview_raw["2단계내신"] == "70"
    assert interview_raw["2단계면접"] == "30"
    assert interview_logic["stage_weights"]["stage1_multiplier"] == "20"
    assert interview_logic["stage_weights"]["stage2_record"] == "70"
    assert interview_logic["stage_weights"]["stage2_interview"] == "30"
    assert interview_logic["grade_points"] == {
        "1": "80.0", "2": "70.0", "3": "60.0", "4": "50.0", "5": "40.0",
        "6": "30.0", "7": "20.0", "8": "10.0", "9": "0.0",
    }

    for uid in [78, 85]:
        regional = _row(uid)
        raw = _json(regional, "raw_json")
        logic = _json(regional, "score_logic_json")
        assert raw["정원"] == "6"
        assert raw["검정고시"] == "X"
        assert raw["내신교과"] == "40"
        assert raw["내신기타"] == "진로선택 40"
        assert logic["stage_weights"]["stage2_record"] == "40"
        assert logic["stage_weights"]["stage2_career"] == "40"
        assert logic["stage_weights"]["stage2_attendance"] == "20"
        assert logic["stage_weights"]["stage2_other"] == ""
        assert _json(regional, "admission_meta_json")["stage2"]["other"] == ""
        assert logic["grade_points"] == {
            "1": "40.0", "2": "35.0", "3": "30.0", "4": "25.0", "5": "20.0",
            "6": "15.0", "7": "10.0", "8": "5.0", "9": "0.0",
        }


def test_keimyung_eligibility_sidecars_match_official_exclusions():
    for uid in [74, 80, 86, 89]:
        eligibility = _json(_row(uid), "eligibility_json")
        normalized = eligibility["normalized"]
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["sports_high_school"] == "X"
        assert eligibility["special_purpose_high_school"] == "X"
        assert normalized["검정고시"] is False
        assert normalized["체육고"] is False
        assert normalized["특목고"] is False

    for uid in [78, 85]:
        eligibility = _json(_row(uid), "eligibility_json")
        normalized = eligibility["normalized"]
        assert eligibility["qualification_exam"] == "X"
        assert normalized["검정고시"] is False
        assert normalized["체육고"] is True

    eligibility = _json(_row(79), "eligibility_json")
    normalized = eligibility["normalized"]
    assert eligibility["qualification_exam"] == "O"
    assert normalized["검정고시"] is True


def test_keimyung_rural_current_quotas_and_raw_exclusions_match_official_rows():
    expected = {
        74: ("사회체육학과", "3"),
        80: ("스포츠마케팅학과", "2"),
        86: ("실버스포츠복지학과", "2"),
        89: ("체육학과", "3"),
    }
    for uid, (department, quota) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        assert row["department"] == department
        assert row["admission_track"] == "농어촌"
        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert raw["검정고시"] == "X"
        assert raw["체육고"] == "X"


def test_keimyung_arts_practical_deduction_distinguishes_time_penalty_and_score_gap():
    row = _row(90)
    raw = _json(row, "raw_json")
    practical = _json(row, "practical_events_json")
    assert raw["실기1감점수"] == "0.6"
    assert practical["first_deduction"] == "1.5"
    assert practical["events"] == [
        {"name": "Z자 달리기", "points": "50%"},
        {"name": "제자리 멀리뛰기", "points": "50%"},
    ]


if __name__ == "__main__":
    for test in [
        test_keimyung_official_pdf_hash_is_locked,
        test_keimyung_official_text_hash_is_locked,
        test_keimyung_top_level_official_source_hashes_are_synced,
        test_keimyung_formula_keys_and_minimum_csat_match_official_guide,
        test_keimyung_regional_career_attendance_full_score,
        test_keimyung_regional_attendance_deduction,
        test_keimyung_arts_track_preserves_practical_split,
        test_keimyung_interview_stage_scales_record_to_70,
        test_keimyung_holistic_tracks_do_not_calculate,
        test_keimyung_current_db_matches_official_interview_and_regional_rows,
        test_keimyung_eligibility_sidecars_match_official_exclusions,
        test_keimyung_rural_current_quotas_and_raw_exclusions_match_official_rows,
        test_keimyung_arts_practical_deduction_distinguishes_time_penalty_and_score_gap,
    ]:
        test()
    print("keimyung_formula_tests_ok")
