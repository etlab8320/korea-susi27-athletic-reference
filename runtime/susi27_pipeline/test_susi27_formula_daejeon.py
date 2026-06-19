import json
import sqlite3

import pytest

from susi27_university_formula_plugins import SubjectRecord, calculate


EXPECTED_KEYS = {
    "141": "DAEJEON_2027_SPORTS_PRACTICAL_RECORD40_PRACTICAL60",
    "142": "DAEJEON_2027_RURAL_GENERAL_RECORD100",
    "143": "DAEJEON_2027_SPORTS_PRACTICAL_RECORD40_PRACTICAL60",
    "144": "DAEJEON_2027_HYEHWA_DOCUMENT_NON_CALCULATION",
}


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
        SubjectRecord(1, 1, "국어", "국어1", 2, 1, None),
        SubjectRecord(1, 2, "국어", "국어2", 2, 2, None),
        SubjectRecord(2, 1, "국어", "국어3제외", 2, 5, None),
        SubjectRecord(1, 1, "영어", "영어1", 2, 2, None),
        SubjectRecord(1, 2, "영어", "영어2", 2, 3, None),
        SubjectRecord(1, 1, "수학", "수학1", 2, 4, None),
        SubjectRecord(1, 2, "수학", "수학2", 2, 5, None),
        SubjectRecord(1, 1, "한국사", "한국사1", 2, 1, None),
        SubjectRecord(1, 2, "사회", "사회1", 2, 6, None),
        SubjectRecord(2, 1, "과학", "과학1제외", 2, 7, None),
        SubjectRecord(2, 1, "사회", "진로제외", 2, None, "A"),
        SubjectRecord(3, 2, "국어", "3-2반영", 2, 1, None),
    ]


def test_daejeon_formula_keys_and_minimum_csat_are_normalized():
    for uid, formula_key in EXPECTED_KEYS.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_daejeon_practical_track_uses_official_group_top2_and_attendance():
    result = calculate(_row("141"), _subjects(), {"unexcused_absence_days": 7, "unexcused_late": 1, "unexcused_early_leave": 3})

    assert result.status == "ready"
    assert result.formula_key == EXPECTED_KEYS["141"]
    assert result.record_score == pytest.approx(379.25)
    assert result.record_full_score == pytest.approx(400.0)
    assert result.practical_full_score == pytest.approx(600.0)
    assert result.full_practical_total == pytest.approx(979.25)
    assert result.reflected_average_grade == pytest.approx(2.875)
    assert len(result.selected_subjects) == 8


def test_daejeon_attendance_metadata_matches_official_scored_components():
    expected = {
        "141": "40",
        "142": "100",
        "143": "40",
    }
    for uid, full_score in expected.items():
        attendance = _json(_row(uid)["attendance_logic_json"])
        assert attendance["calculation_status"] == "separate_attendance_component"
        assert attendance["attendance_full_score"] == full_score
        assert attendance["score_table"]["0-2"] == full_score


def test_daejeon_rural_track_uses_record100_scale():
    result = calculate(_row("142"), _subjects(), {"unexcused_absence_days": 7, "unexcused_late": 1, "unexcused_early_leave": 3})

    assert result.status == "ready"
    assert result.formula_key == EXPECTED_KEYS["142"]
    assert result.record_score == pytest.approx(975.25)
    assert result.record_full_score == pytest.approx(1000.0)
    assert result.practical_full_score == pytest.approx(0.0)


def test_daejeon_hyehwa_track_is_non_calculation():
    result = calculate(_row("144"), _subjects(), {})

    assert result.status == "non_calculation_track"
    assert result.formula_key == EXPECTED_KEYS["144"]
    assert result.record_score is None
