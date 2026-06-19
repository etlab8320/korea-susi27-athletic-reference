from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

ACTIVE_PDF_SHA256 = "b9061b92f10c650fee8ee267ba3b4dfa4c95d78269f6becb60ed5bc0411afeb6"
FETCHED_PDF_SHA256 = "f32fd90ce9be8c3c5f24063d9588047f9f6fdddec206d74a6a3a61c0e9fcf7a6"
ACTIVE_TEXT_SHA256 = "4c1b34c8ed1bd56439504208923eccc6d56bd91373de063fe4d6b96e8f5658da"
FETCHED_TEXT_SHA256 = "b32821ec1b45b07a8eff28896ba895a77916705494d5df7f019aa1851d156861"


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
    achievement_ratio: object = 0


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(value):
    return json.loads(value)


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='397'
    """
    return dict(con.execute(query).fetchone())


def _subjects(rank_grade=1):
    groups = ["국어", "영어", "수학", "사회", "과학", "한국사"] * 2
    semesters = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 1)] * 2
    rows = [
        Subject(semesters[idx][0], semesters[idx][1], group, f"{group}{idx}", rank_grade=rank_grade)
        for idx, group in enumerate(groups)
    ]
    rows.extend([
        Subject(2, 1, "국어", "진로A1", rank_grade=None, achievement="A", achievement_ratio=0),
        Subject(2, 1, "영어", "진로A2", rank_grade=None, achievement="A", achievement_ratio=0),
        Subject(2, 1, "수학", "진로A3", rank_grade=None, achievement="A", achievement_ratio=0),
    ])
    return rows


def _subjects_with_average(target_grade):
    rows = []
    for index in range(15):
        rows.append(Subject(1 + index % 3, 1, "국어", f"국어{index}", rank_grade=target_grade))
    return rows


def test_hoseo_full_score_from_final_susi_guide():
    result = calculate(_row(), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "HOSEO_2027_SOCIAL_PE_RECORD200_PRACTICAL800"
    assert any("2026-06-11" in item for item in result.evidence)


def test_hoseo_grade_band_for_20_percent_record_score():
    result = calculate(_row(), _subjects(rank_grade=5), {"practical_score": 800})
    assert result.status == "ready"
    assert result.record_score == 140.0
    assert result.full_practical_total == 940.0


def test_hoseo_practical_event_scores_average_times_eight():
    result = calculate(_row(), _subjects(), {"practical_event_scores": [100, 95, 90]})
    assert result.status == "ready"
    assert result.practical_full_score == 760.0
    assert result.full_practical_total == 960.0


def test_hoseo_school_violence_uses_20_percent_column():
    result = calculate(_row(), _subjects(), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.full_practical_total == 984.0


def test_hoseo_graduate_includes_third_grade_second_semester():
    subjects = [
        Subject(1 + index % 3, 1, "국어", f"국어{index}", rank_grade=9)
        for index in range(12)
    ]
    subjects.append(Subject(3, 2, "국어", "졸업자반영국어", rank_grade=1))

    current = calculate(_row(), subjects, {})
    graduate = calculate(_row(), subjects, {"is_graduate": True})

    assert current.record_score == 0.0
    assert graduate.record_score == 60.0


def test_hoseo_official_source_hashes_are_locked():
    active_pdf = "source_files/pdfs_official/호서대학교/2027_호서대학교_수시모집요강.pdf"
    fetched_pdf = "verify_27_audit/fetched_pdfs/호서대학교.pdf"
    active_text = "texts/pdfs_official__호서대학교__2027_호서대학교_수시모집요강.txt"
    fetched_text = "verify_27_audit/fetched_pdfs/호서대학교.txt"
    assert _sha256(active_pdf) == ACTIVE_PDF_SHA256
    assert _sha256(fetched_pdf) == FETCHED_PDF_SHA256
    assert _sha256(active_text) == ACTIVE_TEXT_SHA256
    assert _sha256(fetched_text) == FETCHED_TEXT_SHA256


def test_hoseo_current_db_preserves_ten_interval_grade_table():
    row = _row()
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    admission = _json(row["admission_meta_json"])
    eligibility = _json(row["eligibility_json"])
    intervals = score_logic["grade_interval_points"]
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["formula_key"] == "HOSEO_2027_SOCIAL_PE_RECORD200_PRACTICAL800"
    assert len(intervals) == 10
    assert intervals[8] == {
        "average_grade": "8.50~8.99",
        "interval": "9구간",
        "student_record_20_percent_score": "40",
    }
    assert intervals[9] == {
        "average_grade": "9.00",
        "interval": "10구간",
        "student_record_20_percent_score": "0",
    }
    assert score_logic["grade_points"]["9"] == "0"
    assert "8.50~8.99" in score_logic["grade_points_note"]
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_hoseo_average_grade_8_6_gets_ninth_interval_40_points():
    result = calculate(_row(), _subjects_with_average(8.6), {"practical_score": 800})
    assert result.status == "ready"
    assert result.reflected_average_grade == 8.6
    assert result.record_score == 40.0
    assert result.full_practical_total == 840.0


def test_hoseo_average_grade_9_0_gets_tenth_interval_zero_points():
    result = calculate(_row(), _subjects_with_average(9.0), {"practical_score": 800})
    assert result.status == "ready"
    assert result.reflected_average_grade == 9.0
    assert result.record_score == 0.0
    assert result.full_practical_total == 800.0


if __name__ == "__main__":
    for test in [
        test_hoseo_full_score_from_final_susi_guide,
        test_hoseo_grade_band_for_20_percent_record_score,
        test_hoseo_practical_event_scores_average_times_eight,
        test_hoseo_school_violence_uses_20_percent_column,
        test_hoseo_graduate_includes_third_grade_second_semester,
        test_hoseo_official_source_hashes_are_locked,
        test_hoseo_current_db_preserves_ten_interval_grade_table,
        test_hoseo_average_grade_8_6_gets_ninth_interval_40_points,
        test_hoseo_average_grade_9_0_gets_tenth_interval_zero_points,
    ]:
        test()
    print("hoseo_formula_tests_ok")
