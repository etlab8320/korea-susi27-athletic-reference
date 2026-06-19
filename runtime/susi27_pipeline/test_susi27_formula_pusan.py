from dataclasses import dataclass
import hashlib
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "59cfae3549ad71f0f255cfc35ea704243d2958be10cea95caae2c8d1f33923b4"
OFFICIAL_TEXT_SHA256 = "7a920d123f56ecde0e3974779489801893e3f3e3abad9beeb92cf359a3c280dd"
SPORTS_SCIENCE_MINIMUM_CSAT = "상위 2개 영역 등급 합 5 이내, 한국사 4등급 이내"
PE_PRACTICAL_MINIMUM_CSAT = (
    "국어, 수학, 영어, 사회/과학탐구 4개 영역 중 3개 영역 이상 응시하고, "
    "이 중 상위 2개 영역 등급 합 6 이내, 한국사 4등급 이내"
)


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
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
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    return [
        Subject(1, 1, "국어", "국어1", 2, 1),
        Subject(1, 1, "수학", "수학1", 2, 1),
        Subject(1, 1, "영어", "영어1", 2, 1),
        Subject(1, 1, "사회", "사회1", 2, 1),
        Subject(1, 1, "과학", "과학1", 2, 1),
        Subject(2, 1, "한국사", "한국사", 2, 1),
        Subject(2, 1, "국어", "진로A", 2, None, "A"),
    ]


def test_pusan_pe_practical_track_is_course40_practical60():
    result = calculate(_row(203), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "PUSAN_2027_OFFICIAL_COURSE_PRACTICAL_QUALITATIVE"
    assert result.record_score == 40.0
    assert result.record_full_score == 40.0
    assert result.practical_full_score == 60.0
    assert result.full_practical_total == 100.0


def test_pusan_official_source_and_verify3_contract():
    with open("source_files/pdfs_official/부산대학교/2027_부산대학교_수시모집요강.pdf", "rb") as pdf_file:
        assert hashlib.sha256(pdf_file.read()).hexdigest() == OFFICIAL_PDF_SHA256
    with open("texts/pdfs_official__부산대학교__2027_부산대학교_수시모집요강.txt", "rb") as text_file:
        assert hashlib.sha256(text_file.read()).hexdigest() == OFFICIAL_TEXT_SHA256

    rural = _row(202)
    rural_raw = json.loads(rural["raw_json"])
    rural_eligibility = json.loads(rural["eligibility_json"])
    assert rural_raw["검정고시"] == "X"
    assert rural_raw["체육고"] == "X"
    assert rural_eligibility["qualification_exam"] == "X"
    assert rural_eligibility["sports_high_school"] == "X"
    assert rural_eligibility["normalized"]["검정고시"] is False
    assert rural_eligibility["normalized"]["체육고"] is False

    social = _row(210)
    social_raw = json.loads(social["raw_json"])
    social_eligibility = json.loads(social["eligibility_json"])
    assert social_raw["검정고시"] == "O"
    assert social_eligibility["qualification_exam"] == "O"
    assert social_eligibility["normalized"]["검정고시"] is True

    expected_minimums = {
        202: {"has_minimum": False, "detail": "없음"},
        203: {"has_minimum": True, "detail": PE_PRACTICAL_MINIMUM_CSAT},
        204: {"has_minimum": False, "detail": "없음"},
        210: {"has_minimum": False, "detail": "없음"},
        211: {"has_minimum": True, "detail": SPORTS_SCIENCE_MINIMUM_CSAT},
    }
    for uid, expected in expected_minimums.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission_meta = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])
        assert raw["minimum_csat"] == expected
        assert score_logic["minimum_csat"] == expected
        assert admission_meta["minimum_csat"] == expected
        assert eligibility["minimum_csat"] == expected


def test_pusan_rural_and_low_income_pe_tracks_share_practical_formula():
    rural = calculate(_row(202), _perfect_subjects(), {})
    low_income = calculate(_row(204), _perfect_subjects(), {})
    assert rural.record_full_score == 40.0
    assert rural.practical_full_score == 60.0
    assert rural.full_practical_total == 100.0
    assert low_income.record_full_score == 40.0
    assert low_income.practical_full_score == 60.0
    assert low_income.full_practical_total == 100.0


def test_pusan_sports_science_course_keeps_qualitative_20_as_max_placeholder():
    result = calculate(_row(211), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 80.0
    assert result.record_full_score == 80.0
    assert result.practical_full_score == 20.0
    assert result.full_practical_total == 100.0
    assert any("학업역량평가" in warning for warning in result.warnings)


def test_pusan_grade_table_uses_7th_grade_90_points():
    subjects = [Subject(1, 1, "국어", "국어7", 2, 7)]
    result = calculate(_row(203), subjects, {"practical_score": 60})
    assert result.record_score == 36.0
    assert result.full_practical_total == 96.0


def test_pusan_practical_raw_score_is_on_60_point_scale():
    result = calculate(_row(203), _perfect_subjects(), {"practical_raw_score": 56})
    assert result.full_practical_total == 96.0


def test_pusan_graduate_context_includes_grade3_semester2():
    subjects = [
        Subject(3, 1, "국어", "졸업예정반영", 2, 1),
        Subject(3, 2, "국어", "졸업자추가반영", 2, 9),
    ]
    current = calculate(_row(203), subjects, {"practical_score": 60})
    graduate = calculate(_row(203), subjects, {"practical_score": 60, "is_graduate": True})

    assert current.record_score == 40.0
    assert graduate.record_score == 20.0
    assert graduate.full_practical_total == 80.0


def test_pusan_school_violence_measure_1_deducts_30_points():
    result = calculate(_row(203), _perfect_subjects(), {"school_violence_measure": 1})
    assert result.full_practical_total == 70.0


def test_pusan_social_consideration_is_non_calculation():
    result = calculate(_row(210), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "PUSAN_2027_SOCIAL_CONSIDERATION_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_pusan_pe_practical_track_is_course40_practical60,
        test_pusan_official_source_and_verify3_contract,
        test_pusan_rural_and_low_income_pe_tracks_share_practical_formula,
        test_pusan_sports_science_course_keeps_qualitative_20_as_max_placeholder,
        test_pusan_grade_table_uses_7th_grade_90_points,
        test_pusan_practical_raw_score_is_on_60_point_scale,
        test_pusan_school_violence_measure_1_deducts_30_points,
        test_pusan_social_consideration_is_non_calculation,
    ]:
        test()
    print("pusan_formula_tests_ok")
