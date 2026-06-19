import json
import sqlite3


def _row(uid):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, q.status q_status, q.reason q_reason,
                   c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.admission_meta_json,
                   c.normalization_status_json
              from db_university_rows d
              left join rule_extraction_queue q using(university_id)
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def test_gunsan_physical_education_general_current_quota_matches_official_pdf():
    row = _row(110)
    raw = _json(row, "raw_json")
    admission_meta = _json(row, "admission_meta_json")

    assert row["university"] == "군산대학교"
    assert row["department"] == "체육학부"
    assert row["admission_track"] == "일반학생"
    assert row["source_status"] == "official_pdf_codex_verified"
    assert row["quota"] == "7"
    assert raw["정원"] == "7"
    assert admission_meta["quota"] == "7"


def test_gunsan_physical_education_general_is_locked_as_non_calculation_track():
    row = _row(110)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    attendance = _json(row, "attendance_logic_json")
    practical = _json(row, "practical_events_json")
    admission_meta = _json(row, "admission_meta_json")
    normalization = _json(row, "normalization_status_json")

    assert row["q_status"] == "non_calculation_track"
    assert normalization["status"] == "non_calculation_track"
    assert score_logic["calculation_scope"] == "non_calculation_track"
    assert score_logic["stage_weights"]["stage2_other"] == "100"
    assert raw["2단계기타"] == "100"
    assert score_logic["grade_points"]["1"] == ""
    assert raw["minimum_csat"]["has_minimum"] is False
    assert score_logic["minimum_csat"]["has_minimum"] is False
    assert admission_meta["minimum_csat"]["has_minimum"] is False
    assert attendance["calculation_status"] == "no_separate_attendance_component"
    assert practical["no_practical"] is True


if __name__ == "__main__":
    test_gunsan_physical_education_general_current_quota_matches_official_pdf()
    test_gunsan_physical_education_general_is_locked_as_non_calculation_track()
    print("gunsan_formula_tests_ok")
