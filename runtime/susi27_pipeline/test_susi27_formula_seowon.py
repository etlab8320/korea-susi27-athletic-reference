from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/서원대학교/2027_서원대학교_수시모집요강.pdf")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/서원대학교.pdf")
TEXT_PATH = Path("texts/pdfs_official__서원대학교__2027_서원대학교_수시모집요강.txt")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/서원대학교.txt")
OFFICIAL_PDF_SHA256 = "b8779dfa1503b243fb56c3ace2704f695d2d8f97be33cf79f116c66887e40bae"
OFFICIAL_TEXT_SHA256 = "41803e5abab9147f8bfedbdfa68a123f7d40f2496c24a40f0bfd00d7e94d1626"
PE_EDU_MINIMUM_CSAT = (
    "수능 국어, 수학, 영어, 탐구(사탐, 과탐, 직탐) 중 상위 2개 영역 등급의 합이 "
    "8등급 이내 (탐구는 상위 1과목 등급 반영)"
)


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
               c.admission_meta_json,
               c.practical_events_json, c.calculation_test_json,
               c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    return [
        Subject(1, 1, "국어", "국어1"),
        Subject(1, 1, "국어", "국어2"),
        Subject(1, 1, "수학", "수학1"),
        Subject(1, 1, "수학", "수학2"),
        Subject(1, 1, "영어", "영어1"),
        Subject(1, 1, "영어", "영어2"),
        Subject(1, 1, "사회", "사회1"),
        Subject(1, 1, "과학", "과학1"),
    ]


def _json(value):
    return json.loads(value)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_seowon_official_pdf_hash_is_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_seowon_leisure_general_has_no_practical_metadata():
    row = _row(239)
    practical = _json(row["practical_events_json"])
    assert row["department"] == "레저스포츠학부"
    assert row["admission_track"] == "일반"
    assert practical["no_practical"] is True
    assert practical["events"] == []
    assert practical["practical_applicability"] == "not_applicable"

    result = calculate(row, _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "SEOWON_2027_TOP8_COURSE100"
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_seowon_creative_interview_uses_55_45():
    row = _row(240)
    raw = _json(row["raw_json"])
    logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    assert raw["2단계내신"] == "55"
    assert raw["2단계면접"] == "45"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
        "550.0", "539.0", "528.0", "517.0", "506.0", "495.0", "484.0", "467.5", "110.0"
    ]
    assert logic["stage_weights"]["stage2_record"] == "55"
    assert logic["stage_weights"]["stage2_interview"] == "45"
    assert logic["grade_points"]["1"] == "550.0"
    assert logic["grade_points"]["9"] == "110.0"
    assert attendance_logic["stage_weight_basis"]["student_record"] == "55"
    assert attendance_logic["stage_weight_basis"]["interview"] == "45"

    result = calculate(row, _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "SEOWON_2027_TOP8_COURSE55_INTERVIEW45"
    assert result.record_full_score == 550.0
    assert result.practical_full_score == 450.0
    assert result.full_practical_total == 1000.0


def test_seowon_special_athlete_separates_attendance_interview_performance():
    row = _row(241)
    raw = _json(row["raw_json"])
    assert raw["2단계내신"] == "10"
    assert raw["2단계출결"] == "10"
    assert raw["2단계면접"] == "30"
    assert raw["2단계기타"] == "50"
    assert row["quota"] == "2"

    result = calculate(row, _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.formula_key == "SEOWON_2027_TOP8_COURSE10_ATTENDANCE10_OTHER80"
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0


def test_seowon_practical_and_performance_quotas_match_official_guide():
    leisure_practical = _row(232)
    healthcare_practical = _row(242)
    leisure_performance = _row(237)
    healthcare_performance = _row(251)

    assert leisure_practical["admission_track"] == "예체능"
    assert leisure_practical["quota"] == "33"
    assert _json(leisure_practical["raw_json"])["정원"] == "33"
    assert healthcare_practical["admission_track"] == "예체능"
    assert healthcare_practical["quota"] == "22"
    assert _json(healthcare_practical["raw_json"])["정원"] == "22"

    for row, quota in [(leisure_performance, "5"), (healthcare_performance, "3")]:
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert raw["2단계내신"] == "10"
        assert raw["2단계출결"] == "10"
        assert raw["2단계면접"] == "30"
        assert raw["2단계기타"] == "50"
        assert logic["stage_weights"]["stage2_record"] == "10"
        assert logic["stage_weights"]["stage2_attendance"] == "10"
        assert logic["stage_weights"]["stage2_interview"] == "30"
        assert logic["stage_weights"]["stage2_other"] == "50"


def test_seowon_healthcare_general_reference_has_no_practical_metadata():
    row = _row(252)
    practical = _json(row["practical_events_json"])
    assert practical["no_practical"] is True
    assert practical["events"] == []
    assert practical["practical_applicability"] == "not_applicable"

    result = calculate(row, _perfect_subjects(), {})
    assert result.formula_key == "SEOWON_2027_TOP8_COURSE100"
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_seowon_rural_eligibility_blocks_exam_and_sports_high_school():
    for uid in (236, 244, 250):
        row = _row(uid)
        raw = _json(row["raw_json"])
        eligibility = _json(row["eligibility_json"])
        assert raw["검정고시"] == "X"
        assert raw["체육고"] == "X"
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["sports_high_school"] == "X"
        assert eligibility["normalized"]["검정고시"] is False
        assert eligibility["normalized"]["체육고"] is False

    assert _row(244)["quota"] == "4이내"
    assert _row(236)["quota"] == "8이내"
    assert _row(250)["quota"] == "6이내"


def test_seowon_specialized_eligibility_is_specialized_only():
    for uid in (243, 261):
        row = _row(uid)
        raw = _json(row["raw_json"])
        eligibility = _json(row["eligibility_json"])
        assert raw["일반고"] == "X"
        assert raw["검정고시"] == "X"
        assert raw["체육고"] == "X"
        assert raw["특성화고"] == "O"
        assert eligibility["general_high_school"] == "X"
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["sports_high_school"] == "X"
        assert eligibility["specialized_vocational_high_school"] == "O"
        assert eligibility["normalized"]["일반고"] is False
        assert eligibility["normalized"]["검정고시"] is False
        assert eligibility["normalized"]["체육고"] is False
        assert eligibility["normalized"]["특성화고"] is True

    assert _row(243)["quota"] == "4이내"


def test_seowon_healthcare_opportunity_quota_is_six_within():
    row = _row(245)
    raw = _json(row["raw_json"])
    assert row["department"] == "헬스케어운동학과"
    assert row["admission_track"] == "기회균등"
    assert row["quota"] == "6이내"
    assert raw["정원"] == "6이내"


def test_seowon_healthcare_creative_interview_uses_55_45_and_quota_10():
    row = _row(258)
    raw = _json(row["raw_json"])
    logic = _json(row["score_logic_json"])
    attendance_logic = _json(row["attendance_logic_json"])
    assert row["quota"] == "10"
    assert raw["정원"] == "10"
    assert raw["2단계내신"] == "55"
    assert raw["2단계면접"] == "45"
    assert logic["stage_weights"]["stage2_record"] == "55"
    assert logic["stage_weights"]["stage2_interview"] == "45"
    assert logic["grade_points"] == {
        "1": "550.0", "2": "539.0", "3": "528.0", "4": "517.0", "5": "506.0",
        "6": "495.0", "7": "484.0", "8": "467.5", "9": "110.0"
    }
    assert logic["sample_output"]["record_score"] == "550"
    assert logic["sample_output"]["interview_score"] == "450"
    assert attendance_logic["stage_weight_basis"]["student_record"] == "55"
    assert attendance_logic["stage_weight_basis"]["interview"] == "45"


def test_seowon_tamgu_subject_group_includes_korean_history():
    row = _row(239)
    logic = _json(row["score_logic_json"])
    subjects = [
        Subject(1, 1, "국어", "국어1", rank_grade=1),
        Subject(1, 2, "국어", "국어2", rank_grade=1),
        Subject(2, 1, "수학", "수학1", rank_grade=1),
        Subject(2, 2, "수학", "수학2", rank_grade=1),
        Subject(1, 1, "영어", "영어1", rank_grade=1),
        Subject(1, 2, "영어", "영어2", rank_grade=1),
        Subject(2, 1, "사회", "사회1", rank_grade=4),
        Subject(2, 2, "과학", "과학1", rank_grade=4),
        Subject(3, 1, "한국사", "한국사1", rank_grade=1),
    ]

    result = calculate(row, subjects, {})
    selected = {(item["category"], item["subject"]) for item in result.selected_subjects}

    assert logic["subject_groups"] == {
        "국어수학": {"groups": ["국어", "수학"], "top_n": 4},
        "영어": {"groups": ["영어"], "top_n": 2},
        "탐구": {"groups": ["사회", "과학", "한국사"], "top_n": 2},
    }
    assert ("한국사", "한국사1") in selected
    assert ("사회", "사회1") in selected or ("과학", "과학1") in selected
    assert len(result.selected_subjects) == 8


def test_seowon_formula_keys_and_minimum_csat_are_normalized_for_service():
    expected_keys = {
        232: "SEOWON_2027_TOP8_COURSE_20_PRACTICAL80",
        235: "SEOWON_2027_TOP8_COURSE100",
        236: "SEOWON_2027_TOP8_COURSE100",
        237: "SEOWON_2027_TOP8_COURSE10_ATTENDANCE10_OTHER80",
        238: "SEOWON_2027_PE_EDU_GENERAL_COURSE60_PRACTICAL40",
        239: "SEOWON_2027_TOP8_COURSE100",
        240: "SEOWON_2027_TOP8_COURSE55_INTERVIEW45",
        241: "SEOWON_2027_TOP8_COURSE10_ATTENDANCE10_OTHER80",
        242: "SEOWON_2027_TOP8_COURSE_20_PRACTICAL80",
        243: "SEOWON_2027_TOP8_COURSE100",
        244: "SEOWON_2027_TOP8_COURSE100",
        245: "SEOWON_2027_TOP8_COURSE100",
        250: "SEOWON_2027_TOP8_COURSE100",
        251: "SEOWON_2027_TOP8_COURSE10_ATTENDANCE10_OTHER80",
        252: "SEOWON_2027_TOP8_COURSE100",
        258: "SEOWON_2027_TOP8_COURSE55_INTERVIEW45",
        261: "SEOWON_2027_TOP8_COURSE100",
    }

    for uid, formula_key in expected_keys.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        admission = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert logic["formula_key"] == formula_key
        assert logic["calculation_readiness"] == "ready_for_sample_calculation"

        for payload in (
            raw["minimum_csat"],
            logic["minimum_csat"],
            admission["minimum_csat"],
            eligibility["minimum_csat"],
        ):
            if uid == 238:
                assert payload["has_minimum"] is True
                assert payload["detail"] == PE_EDU_MINIMUM_CSAT
            else:
                assert payload["has_minimum"] is False
                assert payload["detail"] == "없음"


if __name__ == "__main__":
    for test in [
        test_seowon_official_pdf_hash_is_locked,
        test_seowon_leisure_general_has_no_practical_metadata,
        test_seowon_creative_interview_uses_55_45,
        test_seowon_special_athlete_separates_attendance_interview_performance,
        test_seowon_practical_and_performance_quotas_match_official_guide,
        test_seowon_healthcare_general_reference_has_no_practical_metadata,
        test_seowon_rural_eligibility_blocks_exam_and_sports_high_school,
        test_seowon_specialized_eligibility_is_specialized_only,
        test_seowon_healthcare_opportunity_quota_is_six_within,
        test_seowon_healthcare_creative_interview_uses_55_45_and_quota_10,
        test_seowon_tamgu_subject_group_includes_korean_history,
        test_seowon_formula_keys_and_minimum_csat_are_normalized_for_service,
    ]:
        test()
    print("seowon_formula_tests_ok")
