from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 9
    achievement: object = None


def _row(uid: int) -> dict:
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def test_konkuk_glocal_excludes_misc_subjects_for_pe_practical_tracks():
    subjects = [Subject(1, 1, area, area) for area in ["국어", "영어", "수학", "사회", "한국사"]]
    subjects.append(Subject(1, 1, "기술・가정", "기술가정", rank_grade=1))

    result = calculate(_row(10), subjects, {})

    assert result.status == "ready"
    assert result.record_score == 0.0
    assert result.full_practical_total == 800.0
    assert {item["category"] for item in result.selected_subjects} == {"국어", "영어", "수학", "사회", "한국사"}


def test_konkuk_glocal_career_b_c_use_achievement_ratio_grade_table():
    regular = [
        Subject(1, 1, "국어", "국어", credit=3, rank_grade=9),
        Subject(1, 1, "영어", "영어", credit=3, rank_grade=9),
        Subject(1, 1, "수학", "수학", credit=3, rank_grade=9),
    ]
    career_b = Subject(3, 1, "국어", "심화 국어", credit=2, rank_grade=None, achievement="B")
    career_b.achievement_ratios = {"B": 22.0, "C": 5.0}
    career_c = Subject(3, 1, "영어", "진로 영어", credit=2, rank_grade=None, achievement="C")
    career_c.achievement_ratios = {"B": 22.0, "C": 5.0}

    result = calculate(_row(10), regular + [career_b, career_c], {})

    assert result.status == "ready"
    selected = {item["subject"]: item["converted_grade"] for item in result.selected_subjects}
    assert selected["심화 국어"] == 6
    assert selected["진로 영어"] == 8
    assert result.record_score == 33.846154
    assert result.full_practical_total == 833.846154


def test_konkuk_glocal_practical_rows_expose_official_formula_key():
    for uid in (9, 10):
        row = _row(uid)
        score_logic = json.loads(row["score_logic_json"])

        assert row["admission_track"] == "실기우수자"
        assert score_logic["formula_key"] == "KONKUK_2027_PRACTICAL_RECORD20_PRACTICAL80"
