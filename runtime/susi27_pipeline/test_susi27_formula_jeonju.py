from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/전주대학교/2027_전주대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__전주대학교__2027_전주대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "a1f92e4df5e1a22d4408cd942608bb8a7eda13348a59ae1d23909f15380e4470"
OFFICIAL_TEXT_SHA256 = "413c523578cd870bc7341ec4a2b054f820f33f231d7fb80b7b6442a56efe6f4f"
SOURCE_ROWS = ["323", "350", "351", "352"]
PRACTICAL_KEY = "JJU_2027_OFFICIAL_TOP3GROUP_CREDITWEIGHTED_TO_3_1_PRACTICAL30_70_CAREER_NA"
COURSE_KEY = "JJU_2027_OFFICIAL_TOP3GROUP_CREDITWEIGHTED_TO_3_1_COURSE100_CAREER_BONUS"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 5.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.score_logic_json, c.attendance_logic_json, c.school_info_json,
               c.admission_meta_json, c.eligibility_json, c.calculation_test_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects() -> list[Subject]:
    return [
        Subject(1, 1, "국어", "국어1"),
        Subject(1, 2, "국어", "국어2"),
        Subject(1, 1, "영어", "영어1"),
        Subject(1, 2, "영어", "영어2"),
        Subject(1, 1, "수학", "수학1"),
        Subject(1, 2, "수학", "수학2"),
        Subject(1, 1, "사회", "사회1", rank_grade=9),
        Subject(1, 2, "사회", "사회2", rank_grade=9),
        Subject(1, 1, "과학", "과학1", rank_grade=9),
        Subject(1, 2, "과학", "과학2", rank_grade=9),
    ]


def _subjects_with_career() -> list[Subject]:
    return _subjects() + [
        Subject(2, 1, "과학", "진로과학A", credit=2, rank_grade=None, achievement="A"),
        Subject(2, 2, "사회", "진로사회B", credit=2, rank_grade=None, achievement="B"),
    ]


def _subjects_with_regional_bonus() -> list[Subject]:
    rows = _subjects_with_career()
    rows.extend([
        Subject(2, 1, "국어", "지역국어", credit=4, rank_grade=1),
        Subject(2, 1, "영어", "지역영어", credit=4, rank_grade=1),
        Subject(2, 1, "수학", "지역수학", credit=4, rank_grade=1),
    ])
    return rows


def test_jeonju_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_jeonju_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        school_info = _json(row, "school_info_json")

        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_jeonju_rows_have_official_formula_contracts_and_no_minimum_csat():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}

    practical = _json(_row("323"), "score_logic_json")
    assert _json(_row("323"), "raw_json")["9등급점수"] == "220"
    assert practical["formula_key"] == PRACTICAL_KEY
    assert practical["subject_flags"]["기타"] == "X"
    assert practical["career_subjects"] == "X"
    assert practical["rank_grade_points"]["9"] == "220"

    for uid in ("350", "351"):
        score_logic = _json(_row(uid), "score_logic_json")
        assert score_logic["formula_key"] == COURSE_KEY
        assert score_logic["subject_flags"]["기타"] == "X"
        assert score_logic["career_subjects"] == "O"


def test_jeonju_practical_track_uses_top_three_groups_record_and_practical_without_attendance():
    result = calculate(_row("323"), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == PRACTICAL_KEY
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0
    assert len([row for row in result.selected_subjects if row.get("converted_grade")]) == 6

    attendance = {"unexcused_absence_days": 7, "unexcused_late": 1, "unexcused_early_leave": 3}
    result_with_attendance = calculate(_row("323"), _subjects(), attendance)
    assert result_with_attendance.record_score == 300.0
    assert result_with_attendance.full_practical_total == 1000.0


def test_jeonju_practical_event_scores_and_absence_rule():
    scored = calculate(_row("323"), _subjects(), {"practical_event_scores": [100, 100, 0]})
    absent = calculate(_row("323"), _subjects(), {"practical_absent": True})

    assert scored.full_practical_total == pytest.approx(937.0)
    assert absent.status == "practical_absent_ineligible"
    assert absent.full_practical_total is None


def test_jeonju_course_tracks_apply_career_and_regional_bonus():
    general = calculate(_row("351"), _subjects_with_career(), {})
    regional = calculate(_row("350"), _subjects_with_regional_bonus(), {})

    assert general.status == "ready"
    assert general.formula_key == COURSE_KEY
    assert general.record_score == pytest.approx(1005.0)
    assert general.full_practical_total == pytest.approx(1005.0)
    assert regional.record_score == pytest.approx(1015.0)
    assert regional.record_full_score == pytest.approx(1036.0)


def test_jeonju_school_violence_and_non_calculation_track():
    deducted = calculate(_row("351"), _subjects(), {"school_violence_measure": 4})
    ineligible = calculate(_row("351"), _subjects(), {"school_violence_measure": 8})
    non_calc = calculate(_row("352"), _subjects(), {})

    assert deducted.full_practical_total == pytest.approx(880.0)
    assert ineligible.status == "school_violence_ineligible"
    assert non_calc.status == "non_calculation_track"


if __name__ == "__main__":
    test_jeonju_official_source_hashes_are_locked()
    test_jeonju_top_level_official_source_hashes_are_synced()
    test_jeonju_rows_have_official_formula_contracts_and_no_minimum_csat()
    test_jeonju_practical_track_uses_top_three_groups_record_and_practical_without_attendance()
    test_jeonju_practical_event_scores_and_absence_rule()
    test_jeonju_course_tracks_apply_career_and_regional_bonus()
    test_jeonju_school_violence_and_non_calculation_track()
    print("jeonju_formula_tests_ok")
