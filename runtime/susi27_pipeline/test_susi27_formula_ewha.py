import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row[key] or "{}")


def test_ewha_official_source_hashes_are_locked():
    assert _sha256("source_files/pdfs_official/이화여자대학교/2027_이화여자대학교_수시모집요강.pdf") == "47e790ed7d5ccb498cb31ff44ffaecfc7b72f0c296b42d56a9d56ebd40708cbd"
    assert _sha256("texts/pdfs_official__이화여자대학교__2027_이화여자대학교_수시모집요강.txt") == "4bc92a33f20629073f4a402f21d48b4cce1dd84a8694d4084f3818381322ba12"


def test_ewha_arts_document_track_matches_official_minimum_csat():
    row = _row(318)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    practical = _json(row, "practical_events_json")

    assert row["department"] == "체육과학부"
    assert row["admission_track"] == "예체능서류"
    assert raw["정원"] == "15"
    assert raw["1단계배수"] == "4"
    assert raw["1단계기타"] == "100"
    assert raw["2단계기타"] == "80"
    assert raw["2단계면접"] == "20"
    assert raw["수능최저"] == "O"
    assert raw["최저기준"] == "국어, 수학, 영어, 탐구(사회/과학) 4개 영역 중 3개 영역 등급 합 9 이내"
    assert score_logic["minimum_csat"] == {
        "has_minimum": "O",
        "detail": "국어, 수학, 영어, 탐구(사회/과학) 4개 영역 중 3개 영역 등급 합 9 이내",
    }
    assert practical["no_practical"] is True
    assert practical["practical_full_score"] == "0"
    assert practical["events"] == []


def test_ewha_arts_document_track_is_non_calculation_ready():
    result = calculate(_row(318), [], {})
    assert result.status == "non_calculation_track"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_ewha_official_source_hashes_are_locked,
        test_ewha_arts_document_track_matches_official_minimum_csat,
        test_ewha_arts_document_track_is_non_calculation_ready,
    ]:
        test()
    print("ewha_formula_tests_ok")
