import json
import sqlite3

import pytest

from susi27_university_formula_plugins import SubjectRecord, calculate


SOURCE_ROWS = ["136", "137", "138", "139", "140"]
FORMULA_KEY = "DAEGU_HAANY_2027_TOP9_REGULAR_CAREER3_OFFICIAL"


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json,
               c.admission_meta_json, c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value)


def _subjects():
    return [
        SubjectRecord(1, 1, "국어", "국어1", 4, 1, None),
        SubjectRecord(1, 1, "수학", "수학1", 5, 1, None),
        SubjectRecord(1, 1, "영어", "영어1", 3, 2, None),
        SubjectRecord(1, 2, "사회", "사회1", 2, 3, None),
        SubjectRecord(1, 2, "과학", "과학1", 4, 4, None),
        SubjectRecord(1, 2, "한국사", "한국사1", 3, 5, None),
        SubjectRecord(2, 1, "국어", "국어2", 1, 2, None),
        SubjectRecord(2, 1, "수학", "수학2", 2, 2, None),
        SubjectRecord(2, 1, "영어", "영어2", 3, 3, None),
        SubjectRecord(2, 2, "사회", "사회2", 4, 4, None),
        SubjectRecord(2, 2, "과학", "과학2", 5, 5, None),
        SubjectRecord(3, 1, "국어", "국어3", 3, 6, None),
        SubjectRecord(3, 1, "영어", "영어3", 3, 7, None),
        SubjectRecord(3, 2, "국어", "제외3-2", 5, 1, None),
        SubjectRecord(2, 1, "사회", "사회진로A", 5, None, "A"),
        SubjectRecord(2, 2, "과학", "과학진로B", 1, None, "B"),
        SubjectRecord(3, 1, "영어", "영어진로C", 4, None, "C"),
        SubjectRecord(3, 1, "한국사", "한국사진로제외", 4, None, "A"),
    ]


def test_daegu_haany_db_formula_keys_and_minimum_csat_are_normalized():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert logic["formula_key"] == FORMULA_KEY
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_daegu_haany_general_track_uses_top9_regular_and_top3_career():
    result = calculate(_row("138"), _subjects(), {})

    assert result.status == "ready"
    assert result.formula_key == FORMULA_KEY
    assert result.record_score == pytest.approx(996.38)
    assert result.record_full_score == pytest.approx(1000.0)
    assert result.reflected_average_grade == pytest.approx(2.353)
    assert len([item for item in result.selected_subjects if item.get("source") == "regular"]) == 9
    assert len([item for item in result.selected_subjects if item.get("source") == "career"]) == 3


def test_daegu_haany_interview_track_adds_grade12_attendance_table():
    result = calculate(_row("137"), _subjects(), {"unexcused_absence_days": 7})

    assert result.status == "ready"
    assert result.record_score == pytest.approx(743.83)
    assert result.record_full_score == pytest.approx(750.0)
    assert result.full_practical_total == pytest.approx(993.83)
    assert any(item["category"] == "출결" and item["point"] == 146.0 for item in result.selected_subjects)


def test_daegu_haany_practical_track_exposes_900_practical_full_score():
    result = calculate(_row("136"), _subjects(), {})

    assert result.status == "ready"
    assert result.record_score == pytest.approx(99.64)
    assert result.record_full_score == pytest.approx(100.0)
    assert result.practical_full_score == pytest.approx(900.0)
    assert result.full_practical_total == pytest.approx(999.64)
