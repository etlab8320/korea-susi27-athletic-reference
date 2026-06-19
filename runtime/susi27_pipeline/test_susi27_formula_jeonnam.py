from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/전남대학교/2027_전남대학교_수시모집요강.pdf")
OFFICIAL_PDF_SHA256 = "4001f0044701c305fb25b82613845b0c1644081db7d263487cd7137bad0baae2"
OFFICIAL_GRADE_SCORES = {
    "1등급점수": "720.0",
    "2등급점수": "711.0",
    "3등급점수": "702.0",
    "4등급점수": "693.0",
    "5등급점수": "684.0",
    "6등급점수": "675.0",
    "7등급점수": "666.0",
    "8등급점수": "657.0",
    "9등급점수": "540.0",
}


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _row():
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, q.status q_status, q.reason q_reason,
                   c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.calculation_test_json,
                   c.normalization_status_json
              from db_university_rows d
              left join rule_extraction_queue q using(university_id)
              left join susi_calculation_rules c using(university_id)
             where d.university_id='317'
        """
        return dict(con.execute(query).fetchone())


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects(regular_grade=1, career_achievement="A"):
    regular = [
        Subject(1, 1, "국어", "국어1", rank_grade=regular_grade),
        Subject(1, 2, "영어", "영어1", rank_grade=regular_grade),
        Subject(2, 1, "수학", "수학1", rank_grade=regular_grade),
        Subject(2, 2, "한국사", "한국사1", rank_grade=regular_grade),
        Subject(3, 1, "사회", "사회미반영", rank_grade=9),
        Subject(3, 1, "과학", "과학미반영", rank_grade=9),
    ]
    career = [
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement=career_achievement),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement=career_achievement),
        Subject(3, 1, "수학", "진로수학", rank_grade=None, achievement=career_achievement),
    ]
    return regular + career


def test_jeonnam_pe_full_score():
    result = calculate(_row(), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 800.0
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 200.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "JEONNAM_2027_PE_EDU_RECORD800_PRACTICAL200"
    assert any("수능최저" in item for item in result.evidence)


def test_jeonnam_verify3_contract_keeps_attendance_separate_from_grade_scores():
    row = _row()
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    attendance_logic = json.loads(row["attendance_logic_json"])

    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert {key: raw[key] for key in OFFICIAL_GRADE_SCORES} == OFFICIAL_GRADE_SCORES
    assert raw["내신교과"] == "90"
    assert raw["내신출결"] == "10"
    assert score_logic["record_full_score"] == 800
    assert score_logic["regular_base_score"] == 528
    assert score_logic["regular_real_score"] == 180
    assert score_logic["career_full_score"] == 12
    assert score_logic["subject_flags"]["국어"] == "O"
    assert score_logic["subject_flags"]["영어"] == "O"
    assert score_logic["subject_flags"]["수학"] == "O"
    assert score_logic["subject_flags"]["한국사"] == "O"
    assert score_logic["subject_flags"]["사회"] == "X"
    assert score_logic["subject_flags"]["과학"] == "X"
    assert score_logic["subject_flags"]["기타"] == "X"
    assert attendance_logic["full_score"] == 80
    assert attendance_logic["base_score"] == 72
    assert attendance_logic["real_score"] == 8


def test_jeonnam_course_and_career_formula():
    result = calculate(_row(), _subjects(regular_grade=3, career_achievement="B"), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 3.0
    assert result.record_score == 777.2
    assert result.full_practical_total == 977.2


def test_jeonnam_attendance_converts_late_early_result_to_absence_days():
    attendance = {"unexcused_absence_days": 1, "unexcused_late": 5, "unexcused_early_leave": 1, "unexcused_result": 2}
    result = calculate(_row(), _subjects(), attendance)
    assert result.status == "ready"
    assert result.record_score == 798.857
    assert result.full_practical_total == 998.857


def test_jeonnam_practical_event_scores_are_scaled_to_200():
    result = calculate(_row(), _subjects(), {"practical_event_scores": [100, 95, 90, 85]})
    assert result.status == "ready"
    assert result.practical_full_score == 185.0
    assert result.full_practical_total == 985.0


def test_jeonnam_practical_absence_is_ineligible():
    result = calculate(_row(), _subjects(), {"practical_event_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


def test_jeonnam_school_violence_deduction_is_capped_at_20():
    single = calculate(_row(), _subjects(), {"school_violence_measure": 3})
    capped = calculate(_row(), _subjects(), {"school_violence_measures": [3, 4, 6]})
    assert single.status == "ready"
    assert single.full_practical_total == 995.0
    assert capped.status == "ready"
    assert capped.full_practical_total == 980.0


if __name__ == "__main__":
    for test in [
        test_jeonnam_pe_full_score,
        test_jeonnam_verify3_contract_keeps_attendance_separate_from_grade_scores,
        test_jeonnam_course_and_career_formula,
        test_jeonnam_attendance_converts_late_early_result_to_absence_days,
        test_jeonnam_practical_event_scores_are_scaled_to_200,
        test_jeonnam_practical_absence_is_ineligible,
        test_jeonnam_school_violence_deduction_is_capped_at_20,
    ]:
        test()
    print("jeonnam_formula_tests_ok")
