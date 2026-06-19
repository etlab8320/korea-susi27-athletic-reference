from dataclasses import dataclass
import hashlib
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "72c08433d71c39a461eb47ee25c3b538360b6ab920eb70c40855a83102130092"
SPORTSCI_KEY = "INU_2027_SPORTSCI_PRACTICAL_KOR40_ENG30_SOC30_ALLSUBJ_CREDITWEIGHTED_GRADE200BASE_TO_3_1_CAREER_NA"
SPORTMED_KEY = "INU_2027_SPORTSMED_PRACTICAL_KOR40_ENG30_SOCorSCI_TOPGROUP30_CREDITWEIGHTED_GRADE200BASE_TO_3_1_GASAN05_CAREER_NA"
PE_KEY = "INU_2027_PEEDU_PRACTICAL_KOR40_ENG30_SOC30_ALLSUBJ_CREDITWEIGHTED_GRADE200BASE_TO_3_1_INTERVIEW20_CAREER_NA"
SELFREC_KEY = "INU_2027_SPORTSMED_SELFREC_DOC100_4X_THEN_DOC70_INTERVIEW30_NONCALC"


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
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.department_rename_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(grade=1):
    rows = []
    for category in ["국어", "영어", "사회", "과학"]:
        rows.append(Subject(1, 1, category, category, 3, grade))
    return rows


def test_incheon_sports_science_record200_practical300():
    result = calculate(_row(312), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == SPORTSCI_KEY
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 500.0


def test_incheon_official_source_and_verify3_contract():
    with open("source_files/pdfs_official/인천대학교/2027_인천대학교_수시모집요강.pdf", "rb") as pdf_file:
        assert hashlib.sha256(pdf_file.read()).hexdigest() == OFFICIAL_PDF_SHA256

    sports_science = _row(312)
    sports_science_raw = json.loads(sports_science["raw_json"])
    sports_science_meta = json.loads(sports_science["admission_meta_json"])
    assert sports_science["department"] == "스포츠과학부"
    assert sports_science_raw["학과명"] == "스포츠과학부"
    assert sports_science_raw["1단계배수"] == ""
    assert sports_science_raw["1단계학생부"] == ""
    assert sports_science_raw["2단계내신"] == "40"
    assert sports_science_raw["2단계실기"] == "60"
    assert sports_science_meta["stage1"]["multiple"] == ""
    assert sports_science_meta["stage1"]["student_record"] == ""
    assert sports_science_meta["stage2"]["student_record"] == "40"
    assert sports_science_meta["stage2"]["practical"] == "60"

    practical_medicine = _row(315)
    practical_medicine_raw = json.loads(practical_medicine["raw_json"])
    practical_medicine_rename = json.loads(practical_medicine["department_rename_json"])
    assert practical_medicine["department"] == "스포츠의학부"
    assert practical_medicine_raw["학과명"] == "스포츠의학부"
    assert practical_medicine_rename["normalized_name"] == "스포츠의학부"
    assert practical_medicine_rename["current_name"] == "스포츠의학부"

    recommendation = _row(322)
    recommendation_raw = json.loads(recommendation["raw_json"])
    recommendation_rename = json.loads(recommendation["department_rename_json"])
    assert recommendation["department"] == "스포츠의학부"
    assert recommendation_raw["학과명"] == "스포츠의학부"
    assert recommendation_rename["normalized_name"] == "스포츠의학부"
    assert recommendation_rename["current_name"] == "스포츠의학부"


def test_incheon_sports_medicine_uses_science_or_social_and_bonus():
    rows = [
        Subject(1, 1, "국어", "국어", 3, 1),
        Subject(1, 1, "영어", "영어", 3, 1),
        Subject(1, 1, "사회", "사회", 3, 9),
        Subject(1, 1, "과학", "과학", 3, 1),
        Subject(2, 1, "과학", "진로과학", 2, None, "A"),
    ]
    result = calculate(_row(315), rows, {})
    assert result.status == "ready"
    assert result.formula_key == SPORTMED_KEY
    assert result.record_score == 200.55
    assert result.full_practical_total == 500.55


def test_incheon_pe_includes_interview_in_calculated_total():
    result = calculate(_row(316), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == PE_KEY
    assert result.record_score == 200.0
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 500.0
    assert not result.warnings


def test_incheon_grade_two_band_and_school_violence_deduction():
    result = calculate(_row(312), _subjects(2), {"school_violence_measure": 4})
    assert result.status == "ready"
    assert result.record_score == 199.4
    assert result.full_practical_total == 484.4


def test_incheon_school_violence_six_to_nine_ineligible():
    result = calculate(_row(312), _subjects(), {"school_violence_measure": 6})
    assert result.status == "incheon_school_violence_ineligible"
    assert result.full_practical_total is None


def test_incheon_self_recommendation_is_non_calculation():
    result = calculate(_row(322), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == SELFREC_KEY


if __name__ == "__main__":
    for test in [
        test_incheon_sports_science_record200_practical300,
        test_incheon_official_source_and_verify3_contract,
        test_incheon_sports_medicine_uses_science_or_social_and_bonus,
        test_incheon_pe_includes_interview_in_calculated_total,
        test_incheon_grade_two_band_and_school_violence_deduction,
        test_incheon_school_violence_six_to_nine_ineligible,
        test_incheon_self_recommendation_is_non_calculation,
    ]:
        test()
    print("incheon_formula_tests_ok")
