import json
import sqlite3


def _row(uid: int) -> dict:
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json, c.admission_meta_json, c.eligibility_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row: dict, key: str) -> dict:
    return json.loads(row.get(key) or "{}")


def test_kookmin_frontier_is_qualitative_track_with_no_minimum_csat():
    row = _row(104)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    meta = _json(row, "admission_meta_json")
    eligibility = _json(row, "eligibility_json")

    assert raw["수능최저"] == "X"
    assert raw["최저기준"] == "없음"
    assert score_logic["calculation_scope"] == "non_calculation_track"
    assert score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert meta["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert eligibility["has_minimum"] == "X"
    assert eligibility["minimum_csat"] == "없음"
    assert score_logic["stage_weights"] == {
        "stage1_multiplier": "3",
        "stage1_other": "",
        "stage1_student_record": "100",
        "stage2_interview": "30",
        "stage2_other": "70",
        "stage2_practical": "0",
        "stage2_record": "",
    }
