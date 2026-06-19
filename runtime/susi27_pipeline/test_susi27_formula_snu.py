import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

OFFICIAL_PDF_SHA256 = "afc6be99ad3254f9c44292f34bd3f7a7fdf8ad6bc0ae0d3dba3cb2d6096da245"
ACTIVE_TEXT_SHA256 = "71a4c8dec0def0741d34050a8ec3aa4748ea343dee70221345a71b6e0792befa"
FETCHED_TEXT_SHA256 = "ccfaefead105fe3dce1239e45193c562ca6d5b88103178fb9a0c0c40cdade467"
REGIONAL_MINIMUM_CSAT = "4개 영역(국어, 수학, 영어, 탐구) 중 3개 영역 등급 합이 7등급 이내 (탐구영역의 등급은 2개 과목 등급 평균을 반영함)"


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.score_logic_json, c.admission_meta_json, c.eligibility_json, c.practical_events_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (uid,)).fetchone())


def _json(value):
    return json.loads(value)


def _minimums(uid):
    row = _row(uid)
    return {
        "raw": _json(row["raw_json"]).get("minimum_csat"),
        "score": _json(row["score_logic_json"]).get("minimum_csat"),
        "admission": _json(row["admission_meta_json"]).get("minimum_csat"),
        "eligibility": _json(row["eligibility_json"]).get("minimum_csat"),
    }


def test_snu_official_source_hashes_are_locked():
    active_pdf = "source_files/pdfs_official/서울대학교/2027_서울대학교_수시모집요강.pdf"
    fetched_pdf = "verify_27_audit/fetched_pdfs/서울대학교.pdf"
    active_text = "texts/pdfs_official__서울대학교__2027_서울대학교_수시모집요강.txt"
    fetched_text = "verify_27_audit/fetched_pdfs/서울대학교.txt"
    assert _sha256(active_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(fetched_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(active_text) == ACTIVE_TEXT_SHA256
    assert _sha256(fetched_text) == FETCHED_TEXT_SHA256


def test_snu_opportunity_track_has_no_minimum_csat_or_practical_test():
    row = _row("230")
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])
    assert row["admission_track"] == "기회균형"
    assert raw["최저기준"] == "미적용"
    assert score_logic["minimum_csat"]["has_minimum"] is False
    assert "수능 최저학력기준 미적용" in score_logic["minimum_csat"]["official_detail"]
    assert practical["no_practical"] is True
    assert "기회균형" in practical["events_empty_reason"]
    assert "지역균형" not in practical["events_empty_reason"]

    result = calculate(row, [], {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SNU_2027_STUDENT_RECORD_COMPREHENSIVE_QUALITATIVE_NOT_NUMERIC"


def test_snu_regional_track_matches_official_minimum_csat_wording():
    row = _row("231")
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])
    assert row["admission_track"] == "지역균형"
    assert raw["수능최저"] == "O"
    assert raw["최저기준"] == REGIONAL_MINIMUM_CSAT
    assert score_logic["minimum_csat"]["has_minimum"] is True
    assert score_logic["minimum_csat"]["official_detail"] == REGIONAL_MINIMUM_CSAT
    assert score_logic["minimum_csat"]["detail"] == REGIONAL_MINIMUM_CSAT
    assert score_logic["minimum_csat"]["grade_sum_max"] == 7
    assert score_logic["minimum_csat"]["required_domain_count"] == 3
    assert score_logic["minimum_csat"]["domains"] == ["국어", "수학", "영어", "탐구"]
    assert practical["no_practical"] is True
    assert "지역균형" in practical["events_empty_reason"]

    result = calculate(row, [], {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SNU_2027_STUDENT_RECORD_COMPREHENSIVE_QUALITATIVE_NOT_NUMERIC"


def test_snu_minimum_csat_metadata_is_normalized_across_json_fields():
    opportunity = _minimums("230")
    for payload in opportunity.values():
        assert payload["has_minimum"] is False
        assert payload["detail"] == "수능 최저학력기준 미적용"

    regional = _minimums("231")
    for payload in regional.values():
        assert payload["has_minimum"] is True
        assert payload["detail"] == REGIONAL_MINIMUM_CSAT
        assert payload["domains"] == ["국어", "수학", "영어", "탐구"]
        assert payload["required_domain_count"] == 3
        assert payload["grade_sum_max"] == 7


if __name__ == "__main__":
    for test in [
        test_snu_official_source_hashes_are_locked,
        test_snu_opportunity_track_has_no_minimum_csat_or_practical_test,
        test_snu_regional_track_matches_official_minimum_csat_wording,
        test_snu_minimum_csat_metadata_is_normalized_across_json_fields,
    ]:
        test()
    print("snu_formula_tests_ok")
