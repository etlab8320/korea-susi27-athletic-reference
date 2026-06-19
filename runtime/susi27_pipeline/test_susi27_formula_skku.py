import hashlib
import json
from pathlib import Path
import sqlite3

ACTIVE_PDF_SHA256 = "674ef0c83b5f85c99e40246200a7acb28f9ceb6a624909162b95230607b305f1"
FETCHED_PDF_SHA256 = "4ea24670875c5783dd4cf279e4f4ce0ec47c9c9eba654fc095b407a4096f47a3"
ACTIVE_TEXT_SHA256 = "49ae9f3082de8378cb8f32c8a7da94fa2bbbda2b28e884d1a5e684c8f23f93f9"
FETCHED_TEXT_SHA256 = "87f05da72380c8827b12024b15f981ef604f55edd213904c8088b7cbd00f7d6e"
OFFICIAL_EVENTS = ["야구", "축구", "농구", "배구", "육상", "검도", "골프", "탁구", "테니스", "배드민턴"]


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _row(university_id="263"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.score_logic_json, c.practical_events_json, c.admission_meta_json,
               c.eligibility_json, c.calculation_test_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (university_id,)).fetchone())


def _json(value):
    return json.loads(value)


def test_skku_official_source_hashes_are_locked():
    assert _sha256("source_files/pdfs_official/성균관대학교/2027_성균관대학교_수시모집요강.pdf") == ACTIVE_PDF_SHA256
    assert _sha256("verify_27_audit/fetched_pdfs/성균관대학교.pdf") == FETCHED_PDF_SHA256
    assert _sha256("texts/pdfs_official__성균관대학교__2027_성균관대학교_수시모집요강.txt") == ACTIVE_TEXT_SHA256
    assert _sha256("verify_27_audit/fetched_pdfs/성균관대학교.txt") == FETCHED_TEXT_SHA256


def test_skku_practical_events_match_official_sports_science_table():
    practical = _json(_row()["practical_events_json"])
    events = practical["events"]
    assert [event["name"] for event in events] == OFFICIAL_EVENTS
    assert [event["gender"] for event in events] == ["남", "남", "남", "남", "남", "남", "남/여", "남/여", "남/여", "남/여"]
    assert practical["event_categories"] == {
        "단체종목": ["야구", "축구", "농구", "배구"],
        "개인종목": ["육상", "검도", "골프", "탁구", "테니스", "배드민턴"],
    }
    assert practical["practical_full_score"] == "40"
    assert practical["practical_weight_percent"] == "40"
    assert "선택한 1개 종목" in practical["selection_rule"]
    assert "단체종목 세부 종목별 최소 1인 이상" in practical["selection_quota_rule"]
    assert "개인종목 세부 종목별 최대 2인" in practical["selection_quota_rule"]


def test_skku_stage_weights_and_total_follow_official_second_stage():
    score_logic = _json(_row()["score_logic_json"])
    calculation_test = _json(_row()["calculation_test_json"])
    assert score_logic["calculation_readiness"] == "non_calculation_track_with_clear_reason"
    assert "정성평가" in score_logic["non_calculation_reason"]
    assert score_logic["stage_weights"]["stage1_multiplier"] == "3"
    assert score_logic["stage_weights"]["stage1_student_record"] == "100"
    assert score_logic["stage_weights"]["stage2_other"] == "20"
    assert score_logic["stage_weights"]["stage2_interview"] == "40"
    assert score_logic["stage_weights"]["stage2_practical"] == "40"
    assert score_logic["sample_output"]["expected_total_score"] == "100"
    assert score_logic["sample_output"]["interview_or_other_max_score_added_for_total_check"] == "60"
    assert score_logic["sample_output"]["practical_score"] == "40"
    assert score_logic["full_score"] == "1000"
    assert calculation_test["sample_output"]["interview_or_other_max_score_added_for_total_check"] == "60"
    assert calculation_test["sample_output"]["practical_score"] == "40"
    assert calculation_test["sample_output"]["expected_total_score"] == "100"
    assert calculation_test["plugin_formula_key"] == "NO_PLUGIN_NON_CALCULATION_PRACTICAL_METADATA"
    assert calculation_test["plugin_self_check_status"] == "non_calculation_track_with_practical_metadata_verified"


def test_skku_minimum_csat_contract_matches_official_tables():
    for university_id in ("262", "263"):
        row = _row(university_id)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        admission_meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


if __name__ == "__main__":
    for test in [
        test_skku_official_source_hashes_are_locked,
        test_skku_practical_events_match_official_sports_science_table,
        test_skku_stage_weights_and_total_follow_official_second_stage,
        test_skku_minimum_csat_contract_matches_official_tables,
    ]:
        test()
    print("skku_formula_tests_ok")
