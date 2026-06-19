from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 4.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid: int) -> dict:
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects() -> list[Subject]:
    return [
        Subject(1, 1, "국어", "국어1", rank_grade=1),
        Subject(1, 2, "국어", "국어2", rank_grade=2),
        Subject(2, 1, "영어", "영어1", rank_grade=1),
        Subject(2, 2, "영어", "영어2", rank_grade=3),
    ]


def test_gachon_main_practical_row_exposes_official_formula_key() -> None:
    row = _row(1)
    score_logic = json.loads(row["score_logic_json"])

    assert row["department"] == "체육전공"
    assert row["admission_track"] == "실기우수자"
    assert score_logic["formula_key"] == "GACHON_2027_PE_PRACTICAL_RECORD30_PRACTICAL70"


def test_gachon_taekwondo_practical_row_registered_from_official_pdf() -> None:
    row = _row(452)
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    practical = json.loads(row["practical_events_json"])
    admission = json.loads(row["admission_meta_json"])

    assert row["university"] == "가천대학교"
    assert row["department"] == "태권도전공"
    assert row["admission_track"] == "실기우수자"
    assert row["quota"] == "30"
    assert raw["학과명"] == "태권도전공"
    assert raw["정원"] == "30"
    assert score_logic["formula_key"] == "GACHON_2027_PE_PRACTICAL_RECORD30_PRACTICAL70"
    assert admission["quota"] == "30"
    assert practical["practical_full_score"] == "700"
    assert [event["name"] for event in practical["events"]] == ["기본차기", "표적차기", "품새"]


def test_gachon_taekwondo_uses_same_record_practical_split_as_official_pdf() -> None:
    result = calculate(_row(452), _subjects(), {})

    assert result.status == "ready"
    assert result.formula_key == "GACHON_2027_PE_PRACTICAL_RECORD30_PRACTICAL70"
    assert result.reflected_average_grade == 1.75
    assert result.record_score == 298.875
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 998.875
