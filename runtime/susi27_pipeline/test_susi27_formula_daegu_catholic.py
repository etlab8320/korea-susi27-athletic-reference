from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/대구가톨릭대학교/2027_대구가톨릭대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__대구가톨릭대학교__2027_대구가톨릭대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "d8e554c3dd34ebabb063324fd4d36465a29aee6400aaa4a3ad64e023b8aa35d2"
OFFICIAL_TEXT_SHA256 = "0184d78bce0c4900a4bfae653d2e63ad6b490dbf07a504547e26cfb080032d67"
PE_GENERAL_CSAT_DETAIL = "수능 3개 영역 등급 합 5 이내 (수학영역은 미적분 또는 기하 응시 필수, 탐구영역은 과학탐구 2과목 평균 반영, 한국사 응시 필수)"
PE_PRACTICAL_CSAT_DETAIL = "수능 2개 영역 등급 합 10 이내 (수학영역 반영 필수, 탐구영역은 사회/과학탐구 2과목 중 상위 1과목 반영, 한국사 응시 필수)"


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
               c.normalization_status_json,
               c.admission_meta_json c_admission_meta_json,
               c.eligibility_json c_eligibility_json,
               c.school_info_json c_school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(value):
    return json.loads(value)


def _life_sports_subjects():
    groups = ["국어", "영어", "수학", "사회", "한국사", "과학"]
    subjects = [Subject(1, 1 + index % 2, groups[index % len(groups)], f"일반{index}") for index in range(8)]
    subjects.extend([
        Subject(2, 1, "국어", "진로A", 1, None, "A"),
        Subject(2, 2, "영어", "진로B", 1, None, "B"),
        Subject(3, 1, "과학", "진로C", 1, None, "C"),
    ])
    return subjects


def _pe_subjects():
    groups = ["국어", "수학", "영어", "사회", "한국사", "과학"]
    subjects = [Subject(1, 1 + index % 2, groups[index % len(groups)], f"일반{index}") for index in range(8)]
    subjects.extend(Subject(2, 1 + index % 2, groups[index % len(groups)], f"진로{index}", 1, None, "A") for index in range(4))
    return subjects


def _bonus_subjects():
    subjects = _pe_subjects()
    subjects.extend([
        Subject(2, 1, "국어", "국어보너스1", 4, 1),
        Subject(2, 1, "수학", "수학보너스1", 4, 1),
        Subject(2, 2, "영어", "영어보너스2", 4, 1),
        Subject(2, 2, "수학", "수학보너스2", 4, 1),
    ])
    return subjects


def test_daegu_catholic_life_practical_is_record200_practical800():
    result = calculate(_row(121), _life_sports_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "DAEGU_CATHOLIC_2027_RECORD80_ATT20_OFFICIAL"


def test_daegu_catholic_life_keeps_attendance_separate_inside_record():
    result = calculate(_row(120), _life_sports_subjects(), {"unexcused_absence_days": 2})
    assert result.status == "ready"
    assert result.record_score == 499.0
    assert result.record_full_score == 500.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 499.0


def test_daegu_catholic_all_regular_grade_nine_applies_official_zero_rule():
    subjects = [
        Subject(1, 1, "국어", "국어", 1, 9),
        Subject(1, 2, "영어", "영어", 1, 9),
        Subject(2, 1, "수학", "수학", 1, 9),
        Subject(2, 2, "사회", "사회", 1, 9),
        Subject(3, 1, "과학", "과학", 1, 9),
    ]

    result = calculate(_row(121), subjects, {"unexcused_absence_days": 0})

    assert result.status == "ready"
    assert result.record_score == 40.0
    assert any("9등급 공식 0점" in item["subject"] for item in result.selected_subjects)


def test_daegu_catholic_official_source_and_verify3_contract():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256

    life_equity = _row(120)
    assert life_equity["admission_track"] == "기회균형선발"
    assert _json(life_equity["raw_json"])["전형명"] == "기회균형선발"
    assert _json(life_equity["c_school_info_json"])["department_rename"]["admission_track_2027"] == "기회균형선발"

    life_rural = _row(122)
    pe_rural = _row(125)
    assert _json(life_rural["raw_json"])["체육고"] == "X"
    assert _json(pe_rural["raw_json"])["체육고"] == "X"
    assert _json(life_rural["c_eligibility_json"])["sports_high_school"] == "X"
    assert _json(pe_rural["c_eligibility_json"])["sports_high_school"] == "X"
    assert _json(life_rural["c_eligibility_json"])["qualification_exam"] == "X"
    assert _json(pe_rural["c_eligibility_json"])["qualification_exam"] == "X"

    pe_general = _row(123)
    pe_practical = _row(124)
    assert _json(pe_general["raw_json"])["최저기준"] == PE_GENERAL_CSAT_DETAIL
    assert _json(pe_practical["raw_json"])["최저기준"] == PE_PRACTICAL_CSAT_DETAIL
    assert _json(pe_general["raw_json"])["minimum_csat"]["has_minimum"] is True
    assert _json(pe_general["raw_json"])["minimum_csat"]["detail"] == PE_GENERAL_CSAT_DETAIL
    assert _json(pe_practical["raw_json"])["minimum_csat"]["has_minimum"] is True
    assert _json(pe_practical["raw_json"])["minimum_csat"]["detail"] == PE_PRACTICAL_CSAT_DETAIL
    assert _json(pe_general["c_admission_meta_json"])["minimum_csat"]["has_minimum"] == "O"
    assert _json(pe_general["c_admission_meta_json"])["minimum_csat"]["detail"] == PE_GENERAL_CSAT_DETAIL
    assert _json(pe_practical["c_admission_meta_json"])["minimum_csat"]["has_minimum"] == "O"
    assert _json(pe_practical["c_admission_meta_json"])["minimum_csat"]["detail"] == PE_PRACTICAL_CSAT_DETAIL

    for uid in [120, 121, 122, 125]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        meta = _json(row["c_admission_meta_json"])
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert meta["minimum_csat"]["has_minimum"] is False


def test_daegu_catholic_pe_general_uses_12_subject_rule():
    result = calculate(_row(123), _pe_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 500.0
    assert result.record_full_score == 500.0
    assert len([item for item in result.selected_subjects if item.get("source") in {"common_general_rank_grade", "career_achievement"}]) == 12


def test_daegu_catholic_pe_practical_has_csat_but_score_split_is_200_800():
    result = calculate(_row(124), _pe_subjects(), {"unexcused_absence_days": 22})
    assert result.status == "ready"
    assert result.record_score == 196.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 996.0


def test_daegu_catholic_course_bonus_only_for_eligible_tracks():
    result = calculate(_row(123), _bonus_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 508.0
    assert result.full_practical_total == 508.0


def test_daegu_catholic_no_course_bonus_for_rural():
    result = calculate(_row(125), _bonus_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 500.0


if __name__ == "__main__":
    for test in [
        test_daegu_catholic_life_practical_is_record200_practical800,
        test_daegu_catholic_life_keeps_attendance_separate_inside_record,
        test_daegu_catholic_official_source_and_verify3_contract,
        test_daegu_catholic_pe_general_uses_12_subject_rule,
        test_daegu_catholic_pe_practical_has_csat_but_score_split_is_200_800,
        test_daegu_catholic_course_bonus_only_for_eligible_tracks,
        test_daegu_catholic_no_course_bonus_for_rural,
    ]:
        test()
    print("daegu_catholic_formula_tests_ok")
