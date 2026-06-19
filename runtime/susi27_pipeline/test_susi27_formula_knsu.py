from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "d84a6696a4356f4c47e047550dc688e255ff75f942ead7cde080c48ed30716a6"
OFFICIAL_TEXT_SHA = "aaa2cd39c535bd2e9516607c96af8b06ac7236107163b59c7ac05a20d86fa50c"
SOURCE_ROWS = ("343", "344", "345", "346", "347", "357", "361", "362", "363", "364", "365")
FORMULA_KEY = "KNSU_2027_OFFICIAL_STAGE_SCORE"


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
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1):
    return [
        Subject(1, 1, "국어", "국어", 1, rank_grade),
        Subject(1, 1, "영어", "영어", 1, rank_grade),
        Subject(1, 1, "수학", "수학", 1, rank_grade),
        Subject(1, 1, "사회", "사회", 1, rank_grade),
        Subject(1, 1, "과학", "과학", 1, rank_grade),
    ]


def _semester_subjects():
    return [
        Subject(1, 1, "국어", "1학년", 1, 1),
        Subject(2, 1, "국어", "2학년", 1, 1),
        Subject(3, 1, "국어", "3학년1학기", 1, 1),
        Subject(3, 2, "국어", "졸업자3학년2학기", 1, 9),
    ]


def _json(row, key):
    value = row.get(key)
    return json.loads(value or "{}")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_knsu_nursing_welfare_practical_stage_full_scores():
    result = calculate(_row(343), _subjects(3), {})
    assert result.status == "ready"
    assert result.record_score == 780.0
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 200.0
    assert result.full_practical_total == 980.0


def test_knsu_official_source_hashes_are_locked():
    assert _sha256("verify_27_audit/fetched_pdfs/한국체육대학교.pdf") == OFFICIAL_PDF_SHA
    assert _sha256("source_files/pdfs_official/한국체육대학교/2027_한국체육대학교_수시모집요강.pdf") == OFFICIAL_PDF_SHA
    assert _sha256("verify_27_audit/fetched_pdfs/한국체육대학교.txt") == OFFICIAL_TEXT_SHA
    assert _sha256("texts/pdfs_official__한국체육대학교__2027_한국체육대학교_수시모집요강.txt") == OFFICIAL_TEXT_SHA


def test_knsu_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row, key)
            assert payload["official_pdf_sha256"] == OFFICIAL_PDF_SHA
            assert payload["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_knsu_official_stage_rows_include_korean_history_subject_flag():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        logic = _json(row, "score_logic_json")
        assert logic["subject_flags"]["한국사"] == "O"


def test_knsu_current_db_matches_official_csat_and_no_practical_claims():
    nursing = _row(343)
    nursing_raw = _json(nursing, "raw_json")
    assert nursing_raw["최저기준"] == "국,수,영,탐(1과목) 중 상위 3개 영역 합 10등급 이내 / 한국사 필수응시"
    assert nursing_raw["1단계배수"] == "5"
    assert nursing_raw["2단계내신"] == "80"
    assert nursing_raw["2단계실기"] == "20"
    assert nursing_raw["실기만점"] == "200"

    for uid in [345, 346]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        practical = _json(row, "practical_events_json")
        assert raw["2단계내신"] == "100"
        assert raw["2단계실기"] == ""
        assert raw["실기만점"] == ""
        assert raw["실기1감점수"] == ""
        assert practical["no_practical"] is True
        assert practical["practical_full_score"] == "0"
        assert practical["events"] == []


def test_knsu_social_pe_has_no_practical_and_keeps_attendance_inside_record():
    result = calculate(_row(345), _subjects(3), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 985.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 985.0


def test_knsu_national_merit_uses_record_attendance_and_practical():
    result = calculate(_row(344), _subjects(3), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 791.25
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 200.0
    assert result.full_practical_total == 991.25


def test_knsu_special_pe_includes_interview_in_other_full_score():
    result = calculate(_row(364), _subjects(1), {"practical_score": 270, "interview_score": 80})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 950.0


def test_knsu_stage_rank_grade_can_be_supplied_directly():
    result = calculate(_row(357), _subjects(1), {"knsu_stage_rank_grade": 4})
    assert result.status == "ready"
    assert result.record_score == 820.0
    assert result.record_full_score == 850.0
    assert result.practical_full_score == 150.0
    assert result.full_practical_total == 970.0


def test_knsu_current_student_excludes_third_grade_second_semester_but_graduate_includes_it():
    current = calculate(_row(343), _semester_subjects(), {})
    graduate = calculate(_row(343), _semester_subjects(), {"is_graduate": True})

    assert current.reflected_average_grade == 1.0
    assert current.record_score == 800.0
    assert graduate.reflected_average_grade == 2.6
    assert graduate.record_score == 780.0


def test_knsu_school_violence_deducts_from_total_and_ineligible():
    deducted = calculate(_row(343), _subjects(3), {"school_violence_measure": 4})
    ineligible = calculate(_row(343), _subjects(3), {"school_violence_measure": 5})

    assert deducted.status == "ready"
    assert deducted.record_score == 780.0
    assert deducted.full_practical_total == 960.0
    assert deducted.selected_subjects[-1]["point"] == -20.0
    assert ineligible.status == "knsu_school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_knsu_practical_and_interview_absence_are_ineligible():
    practical_absent = calculate(_row(343), _subjects(3), {"practical_absent": True})
    interview_absent = calculate(_row(364), _subjects(1), {"interview_absent": True})

    assert practical_absent.status == "knsu_practical_absent_ineligible"
    assert practical_absent.formula_key == FORMULA_KEY
    assert interview_absent.status == "knsu_interview_absent_ineligible"
    assert interview_absent.formula_key == FORMULA_KEY


def test_knsu_current_db_matches_official_social_pe_and_youth_rows():
    social = _row(345)
    social_raw = _json(social, "raw_json")
    social_logic = _json(social, "score_logic_json")
    social_practical = _json(social, "practical_events_json")
    assert social_raw["정원"] == "4"
    assert social_raw["1단계배수"] == ""
    assert social_raw["2단계내신"] == "100"
    assert social_raw["2단계실기"] == ""
    assert social_raw["실기만점"] == ""
    assert social_logic["grade_points"] == {
        "1": "800.0", "2": "795.0", "3": "790.0", "4": "785.0", "5": "780.0",
        "6": "775.0", "7": "770.0", "8": "765.0", "9": "760.0",
    }
    assert social_practical["no_practical"] is True
    assert social_practical["practical_full_score"] == "0"

    youth = _row(357)
    youth_raw = _json(youth, "raw_json")
    youth_logic = _json(youth, "score_logic_json")
    youth_practical = _json(youth, "practical_events_json")
    assert youth_raw["정원"] == "5"
    assert youth_raw["2단계내신"] == "85"
    assert youth_raw["2단계실기"] == "15"
    assert youth_raw["실기만점"] == "150"
    assert youth_logic["grade_points"] == {
        "1": "850", "2": "840", "3": "830", "4": "820", "5": "810",
        "6": "800", "7": "790", "8": "780", "9": "770",
    }
    assert youth_practical["practical_full_score"] == "150"


def test_knsu_current_db_matches_official_special_pe_grade_points():
    special = _row(364)
    raw = _json(special, "raw_json")
    logic = _json(special, "score_logic_json")
    assert raw["2단계내신"] == "60"
    assert raw["2단계실기"] == "30"
    assert raw["2단계면접"] == "10"
    assert logic["grade_points"] == {
        "1": "600", "2": "590", "3": "580", "4": "570", "5": "560",
        "6": "550", "7": "540", "8": "530", "9": "520",
    }
    assert logic["stage_weights"]["stage2_interview"] == "10"


def test_knsu_practical_events_match_official_guide_by_department():
    general_events = [{"name": "10M왕복달리기"}, {"name": "제자리멀리뛰기"}, {"name": "메디신볼던지기"}]
    special_events = [{"name": "10M왕복달리기"}, {"name": "메디신볼던지기"}, {"name": "배구블라디테스트"}]
    for uid in [343, 344, 347, 357, 361, 362, 363]:
        practical = _json(_row(uid), "practical_events_json")
        assert practical["events"] == general_events
    for uid in [364, 365]:
        practical = _json(_row(uid), "practical_events_json")
        assert practical["events"] == special_events
    assert _json(_row(345), "practical_events_json")["events"] == []
    assert _json(_row(346), "practical_events_json")["events"] == []


def test_knsu_calculation_sidecars_match_plugin_full_score_contract():
    expected = {
        343: (800.0, 200.0, 1000.0),
        344: (800.0, 200.0, 1000.0),
        345: (1000.0, 0.0, 1000.0),
        346: (1000.0, 0.0, 1000.0),
        347: (800.0, 200.0, 1000.0),
        357: (850.0, 150.0, 1000.0),
        361: (800.0, 200.0, 1000.0),
        362: (700.0, 300.0, 1000.0),
        363: (700.0, 300.0, 1000.0),
        364: (600.0, 400.0, 1000.0),
        365: (600.0, 400.0, 1000.0),
    }
    for uid, (record_full, practical_full, total) in expected.items():
        sidecar = _json(_row(uid), "calculation_test_json")
        assert sidecar["plugin_record_full_score"] == record_full
        assert sidecar["plugin_practical_full_score"] == practical_full
        assert sidecar["plugin_full_practical_total"] == total
        assert sidecar["sample_output"]["record_full_score"] == record_full
        assert sidecar["sample_output"]["other_component_full_score"] == practical_full
        assert sidecar["sample_output"]["expected_total_score"] == total


if __name__ == "__main__":
    for test in [
        test_knsu_nursing_welfare_practical_stage_full_scores,
        test_knsu_official_source_hashes_are_locked,
        test_knsu_db_rows_are_locked_to_official_source_hashes,
        test_knsu_current_db_matches_official_csat_and_no_practical_claims,
        test_knsu_social_pe_has_no_practical_and_keeps_attendance_inside_record,
        test_knsu_national_merit_uses_record_attendance_and_practical,
        test_knsu_special_pe_includes_interview_in_other_full_score,
        test_knsu_stage_rank_grade_can_be_supplied_directly,
        test_knsu_current_student_excludes_third_grade_second_semester_but_graduate_includes_it,
        test_knsu_school_violence_deducts_from_total_and_ineligible,
        test_knsu_practical_and_interview_absence_are_ineligible,
        test_knsu_current_db_matches_official_social_pe_and_youth_rows,
        test_knsu_current_db_matches_official_special_pe_grade_points,
        test_knsu_practical_events_match_official_guide_by_department,
        test_knsu_calculation_sidecars_match_plugin_full_score_contract,
    ]:
        test()
    print("knsu_formula_tests_ok")
