import json
import sqlite3

from susi27_university_formula_plugins import calculate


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


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def test_jeonbuk_rural_rows_are_non_calculation_qualitative_tracks():
    for uid in [331, 348, 349]:
        result = calculate(_row(uid), [], {})
        assert result.status == "non_calculation_track"
        assert result.record_score is None
        assert result.formula_key == "JEONBUK_2027_STUDENT_RECORD_COMPREHENSIVE_DOCUMENT_NON_NUMERIC"


def test_jeonbuk_sports_science_opportunity_is_non_calculation_without_minimum_csat():
    row = _row(331)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    admission = _json(row, "admission_meta_json")
    eligibility = _json(row, "eligibility_json")

    assert row["department"] == "스포츠과학과"
    assert row["admission_track"] == "기회균형"
    assert row["quota"] == "1"
    assert raw["2단계기타"] == "100"
    assert raw["수능최저"] == "미적용"
    assert score_logic["stage_weights"]["stage2_other"] == "100"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}
    assert admission["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}


def test_jeonbuk_rural_eligibility_excludes_sports_and_special_purpose_high_schools():
    for uid in [348, 349]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        eligibility = _json(row, "eligibility_json")
        normalized = eligibility["normalized"]

        assert raw["체육고"] == "X"
        assert eligibility["sports_high_school"] == "X"
        assert eligibility["special_purpose_high_school"] == "X"
        assert normalized["체육고"] is False
        assert normalized["특목고"] is False


if __name__ == "__main__":
    test_jeonbuk_rural_rows_are_non_calculation_qualitative_tracks()
    test_jeonbuk_sports_science_opportunity_is_non_calculation_without_minimum_csat()
    test_jeonbuk_rural_eligibility_excludes_sports_and_special_purpose_high_schools()
    print("jeonbuk_formula_tests_ok")
