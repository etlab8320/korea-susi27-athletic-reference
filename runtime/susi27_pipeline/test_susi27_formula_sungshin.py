from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_TEXT = Path("verify_27_audit/fetched_pdfs/성신여자대학교.txt")
OFFICIAL_TEXT_SHA256 = "5b290f06903c8fbcfec4f805ac39310a4aebf316a2b4c73eec8519c1dbd373e3"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid=264):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.department_rename_json,
               c.calculation_test_json, c.admission_meta_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _subjects():
    return [Subject(1, 1, "국어", "국어1")]


def test_sungshin_official_text_hash_is_locked():
    assert hashlib.sha256(OFFICIAL_TEXT.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA256


def test_sungshin_abolished_pe_major_is_blocked_from_calculation():
    row = _row()
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    rename = _json(row["department_rename_json"])
    calc_test = _json(row["calculation_test_json"])
    meta = _json(row["admission_meta_json"])
    practical = _json(row["practical_events_json"])

    assert row["department"] == "예체능전공"
    assert row["admission_track"] == "지역균형"
    assert row["source_status"] == "not_in_2027_official_guide"
    assert row["q_status"] == "non_calculation_track"
    assert row["quota"] == "0"
    assert raw["정원"] == "0"
    assert raw["수능최저"] == "미해당"
    assert raw["최저기준"] == "2027 공식 모집단위 미존재 행"
    assert raw["codex_not_in_2027_official_guide"] is True
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
    assert raw["N학년비율"] == "not_applicable"

    assert score_logic["calculation_scope"] == "not_in_2027_official_guide"
    assert score_logic["grade_points"] == {}
    assert score_logic["semester_weights"]["N학년"] == "not_applicable"
    assert score_logic["minimum_csat"]["has_minimum"] == "not_applicable"
    assert meta["quota"] == "0"
    assert meta["minimum_csat"]["has_minimum"] == "not_applicable"
    assert rename["department_2027"] == "폐지(2027 모집단위 아님)"
    assert practical["practical_applicability"] == "not_in_2027_official_guide"
    assert calc_test["sample_output"]["expected_total_score"] is None

    result = calculate(row, _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SUNGSHIN_2027_NOT_IN_OFFICIAL_GUIDE"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_sungshin_official_text_hash_is_locked,
        test_sungshin_abolished_pe_major_is_blocked_from_calculation,
    ]:
        test()
    print("sungshin_formula_tests_ok")
