from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


ACTIVE_PDF_PATH = Path("source_files/pdfs_official/백석대학교/2027_백석대학교_수시모집요강.pdf")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/백석대학교.pdf")
ACTIVE_TEXT_PATH = Path("texts/pdfs_official__백석대학교__2027_백석대학교_수시모집요강.txt")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/백석대학교.txt")
EXPECTED_PDF_SHA256 = "fafcb6c019988496decbcffec834fcaf7b1b6e53bfef2ad43cb0150e66f557ea"
EXPECTED_ACTIVE_TEXT_SHA256 = "e0ec94f8875b3cc103bae18bd3743b7a2d37cca7e71584066613e50fb02e0197"
EXPECTED_FETCHED_TEXT_SHA256 = "8462801038637b812cdeee4edf8b6e6d793d5c7c3623f4465d54f10627ab7ef0"
EXPECTED_FORMULA_KEYS = {
    "188": "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL",
    "189": "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL",
    "191": "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL",
    "192": "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL",
    "193": "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL",
    "198": "BAEKSEOK_2027_CREATIVE_TALENT_NON_CALCULATION",
    "200": "BAEKSEOK_2027_CREATIVE_TALENT_NON_CALCULATION",
}


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None
    achievement_a_ratio: object = None
    achievement_ab_ratio: object = None
    achievement_abc_ratio: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    groups = ["국어", "수학", "영어", "사회", "한국사", "과학"]
    subjects = [
        Subject(1 + index // 6, 1 if index >= 12 else 1 + index % 2, groups[index % len(groups)], f"일반{index}", 2, 1)
        for index in range(15)
    ]
    subjects.extend([
        Subject(2, 1, "국어", "진로A1", 1, None, "A", 0),
        Subject(2, 2, "영어", "진로A2", 1, None, "A", 0),
        Subject(3, 1, "과학", "진로A3", 1, None, "A", 0),
    ])
    return subjects


def _raw(row):
    return json.loads(row["raw_json"])


def _score_logic(row):
    return json.loads(row["score_logic_json"])


def _practical(row):
    return json.loads(row["practical_events_json"])


def _eligibility(row):
    return json.loads(row["eligibility_json"])


def _admission_meta(row):
    return json.loads(row["admission_meta_json"])


def test_baekseok_official_sources_are_locked():
    assert hashlib.sha256(ACTIVE_PDF_PATH.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(FETCHED_PDF_PATH.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(ACTIVE_TEXT_PATH.read_bytes()).hexdigest() == EXPECTED_ACTIVE_TEXT_SHA256
    assert hashlib.sha256(FETCHED_TEXT_PATH.read_bytes()).hexdigest() == EXPECTED_FETCHED_TEXT_SHA256


def test_baekseok_sports_science_general_is_record400_practical600():
    result = calculate(_row(188), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.formula_key == "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0


def test_baekseok_formula_keys_and_minimum_csat_are_normalized():
    for uid, formula_key in EXPECTED_FORMULA_KEYS.items():
        row = _row(uid)
        raw = _raw(row)
        score_logic = _score_logic(row)
        admission_meta = _admission_meta(row)
        eligibility = _eligibility(row)

        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_baekseok_special_pe_is_record600_practical400():
    result = calculate(_row(192), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 1000.0


def test_baekseok_career_subjects_use_all_subject_groups():
    subjects = _perfect_subjects()[:15]
    subjects.extend([
        Subject(2, 1, "체육", "스포츠 생활", 1, None, "A", 0),
        Subject(2, 2, "예술", "음악 감상과 비평", 1, None, "A", 0),
        Subject(3, 1, "기술·가정", "정보과학", 1, None, "A", 0),
    ])

    result = calculate(_row(188), subjects, {"unexcused_absence_days": 0})

    assert result.status == "ready"
    assert result.record_score == 400.0


def test_baekseok_career_subjects_without_student_ratio_are_ignored():
    subjects = _perfect_subjects()[:15]
    subjects.extend([
        Subject(2, 1, "국어", "진로A", 1, None, "A"),
        Subject(2, 2, "영어", "진로B", 1, None, "B"),
        Subject(3, 1, "과학", "진로C", 1, None, "C"),
    ])

    result = calculate(_row(188), subjects, {"unexcused_absence_days": 0})

    assert result.status == "ready"
    assert result.record_score == 380.0


def test_baekseok_attendance_table_scales_with_record_percent():
    sports = calculate(_row(188), _perfect_subjects(), {"unexcused_absence_days": 4})
    special = calculate(_row(192), _perfect_subjects(), {"unexcused_absence_days": 4})
    assert sports.record_score == 388.0
    assert special.record_score == 582.0


def test_baekseok_practical_raw_score_scales_from_75_points():
    result = calculate(_row(188), _perfect_subjects(), {"practical_raw_score": 72})
    assert result.status == "ready"
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 976.0


def test_baekseok_school_violence_measures_are_summed():
    result = calculate(_row(188), _perfect_subjects(), {"school_violence_measures": [4, 9]})
    assert result.status == "ready"
    assert result.full_practical_total == 986.0


def test_baekseok_creative_talent_is_non_calculation():
    result = calculate(_row(198), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "BAEKSEOK_2027_CREATIVE_TALENT_NON_CALCULATION"
    assert result.record_score is None
    result = calculate(_row(200), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "BAEKSEOK_2027_CREATIVE_TALENT_NON_CALCULATION"


def test_baekseok_sports_grade_points_include_career_component():
    row = _row(188)
    expected = {
        "1": "360.0",
        "2": "344.0",
        "3": "328.0",
        "4": "312.0",
        "5": "296.0",
        "6": "280.0",
        "7": "268.0",
        "8": "256.0",
        "9": "244.0",
    }
    raw = _raw(row)
    score_logic = _score_logic(row)
    assert score_logic["grade_points"] == expected
    for grade, value in expected.items():
        assert raw[f"{grade}등급점수"] == value


def test_baekseok_special_pe_grade_points_include_career_component():
    row = _row(192)
    expected = {
        "1": "540.0",
        "2": "516.0",
        "3": "492.0",
        "4": "468.0",
        "5": "444.0",
        "6": "420.0",
        "7": "402.0",
        "8": "384.0",
        "9": "366.0",
    }
    raw = _raw(row)
    score_logic = _score_logic(row)
    assert score_logic["grade_points"] == expected
    for grade, value in expected.items():
        assert raw[f"{grade}등급점수"] == value


def test_baekseok_practical_events_match_official_three_events():
    expected_events = ["왕복 달리기", "제자리 멀리 뛰기", "윗몸 일으키기"]
    for uid, full_score in [(188, "600"), (189, "600"), (191, "400"), (192, "400"), (193, "400")]:
        practical = _practical(_row(uid))
        assert practical["no_practical"] is False
        assert practical["practical_full_score"] == full_score
        assert [event["name"] for event in practical["events"]] == expected_events
        assert [event["raw_full_score"] for event in practical["events"]] == [25, 25, 25]


def test_baekseok_regional_and_rural_eligibility_match_official_rules():
    for uid in (189, 193):
        raw = _raw(_row(uid))
        eligibility = _eligibility(_row(uid))
        assert raw["검정고시"] == "X"
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["normalized"]["검정고시"] is False
        assert eligibility["sports_high_school"] == "O"

    rural_row = _row(191)
    rural_raw = _raw(rural_row)
    rural = _eligibility(rural_row)
    assert rural_raw["검정고시"] == "X"
    assert rural_raw["체육고"] == "X"
    assert rural["qualification_exam"] == "X"
    assert rural["sports_high_school"] == "X"
    assert rural["normalized"]["검정고시"] is False
    assert rural["normalized"]["체육고"] is False

    creative_row = _row(200)
    creative_raw = _raw(creative_row)
    creative = _eligibility(creative_row)
    assert creative_raw["검정고시"] == "O"
    assert creative["qualification_exam"] == "O"
    assert creative["normalized"]["검정고시"] is True


if __name__ == "__main__":
    for test in [
        test_baekseok_official_sources_are_locked,
        test_baekseok_sports_science_general_is_record400_practical600,
        test_baekseok_special_pe_is_record600_practical400,
        test_baekseok_career_subjects_use_all_subject_groups,
        test_baekseok_career_subjects_without_student_ratio_are_ignored,
        test_baekseok_attendance_table_scales_with_record_percent,
        test_baekseok_practical_raw_score_scales_from_75_points,
        test_baekseok_school_violence_measures_are_summed,
        test_baekseok_creative_talent_is_non_calculation,
        test_baekseok_sports_grade_points_include_career_component,
        test_baekseok_special_pe_grade_points_include_career_component,
        test_baekseok_practical_events_match_official_three_events,
        test_baekseok_regional_and_rural_eligibility_match_official_rules,
    ]:
        test()
    print("baekseok_formula_tests_ok")
