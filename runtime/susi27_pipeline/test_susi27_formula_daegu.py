import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "45c55f0e3848daad41aeb9844c0820e2a0c6d8886d709ece02237ef455813411"
OFFICIAL_TEXT_SHA256 = "92ea712a5bc46ff0c181a9e4d9416d26ac0d02c2f7055939edefa49a9a9b98e6"
HAKJONG_ROWS = {
    "132": ("스포츠헬스케어학과", "17"),
    "135": ("체육학과", "9"),
}
SOURCE_ROWS = ["126", "127", "128", "129", "130", "131", "132", "133", "134", "135"]
SPORTS_LEISURE_PRACTICAL_EVENTS = ["Z자 달리기", "메디신볼던지기", "제자리멀리뛰기"]


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json,
               c.admission_meta_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(value):
    return json.loads(value)


def test_daegu_hakjong_quotas_match_official_pdf_direct_reading():
    for uid, (department, quota) in HAKJONG_ROWS.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])

        assert row["department"] == department
        assert row["admission_track"] == "학생부종합"
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert raw["2단계기타"] == "100"
        assert score_logic["calculation_scope"] == "non_calculation_track"
        assert score_logic["stage_weights"]["stage2_other"] == "100"
        assert score_logic["grade_points"] == {
            "1": "",
            "2": "",
            "3": "",
            "4": "",
            "5": "",
            "6": "",
            "7": "",
            "8": "",
            "9": "",
        }


def test_daegu_hakjong_tracks_are_not_auto_calculated():
    for uid in HAKJONG_ROWS:
        result = calculate(_row(uid), [], {})
        assert result.status == "non_calculation_track"
        assert result.formula_key == "DAEGU_2027_DOCUMENT_QUALITATIVE_NON_CALCULATION"
        assert result.record_score is None
        assert any("PDF 직접 판독 p.7" in evidence for evidence in result.evidence)
        assert any("정성평가" in warning for warning in result.warnings)


def test_daegu_official_source_hashes_are_preserved():
    for uid in HAKJONG_ROWS:
        row = _row(uid)
        score_logic = json.loads(row["score_logic_json"])
        school_info = json.loads(row["school_info_json"])
        score_source = score_logic["ocr_source_fix_20260611"]
        info_source = school_info["ocr_source_fix_20260611"]

        assert score_source["pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_source["text_sha256"] == OFFICIAL_TEXT_SHA256
        assert info_source["pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert info_source["text_sha256"] == OFFICIAL_TEXT_SHA256
        assert _sha256(row["pdf_rel_path"]) == OFFICIAL_PDF_SHA256
        assert _sha256(row["text_path"]) == OFFICIAL_TEXT_SHA256


def test_daegu_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = json.loads(row["score_logic_json"])
        school_info = json.loads(row["school_info_json"])

        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_daegu_sports_leisure_practical_events_are_present():
    row = _row("127")
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])

    assert row["department"] == "스포츠레저학과"
    assert row["admission_track"] == "예체능실기"
    assert raw["실기만점"] == "800"
    assert practical["no_practical"] is False
    assert practical["practical_full_score"] == "800"
    assert [event["name"] for event in practical["events"]] == SPORTS_LEISURE_PRACTICAL_EVENTS
    assert practical["reflected_event_count"] == 3
    assert score_logic["stage_weights"]["stage2_record"] == "20"
    assert score_logic["stage_weights"]["stage2_practical"] == "80"
    assert score_logic["formula_key"] == "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD20_PRACTICAL80"


def test_daegu_official_formula_keys_and_minimum_csat_are_normalized():
    expected = {
        "126": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD100",
        "127": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD20_PRACTICAL80",
        "128": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD100",
        "129": "DAEGU_2027_DOCUMENT_QUALITATIVE_NON_CALCULATION",
        "130": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD100",
        "131": "DAEGU_2027_NOT_IN_OFFICIAL_GUIDE",
        "132": "DAEGU_2027_DOCUMENT_QUALITATIVE_NON_CALCULATION",
        "133": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD20_PRACTICAL80",
        "134": "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD100",
        "135": "DAEGU_2027_DOCUMENT_QUALITATIVE_NON_CALCULATION",
    }
    for uid, formula_key in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        meta = _json(row["admission_meta_json"])

        assert logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert meta["minimum_csat"]["has_minimum"] is False


def test_daegu_absent_interview_track_is_guarded_from_calculation():
    row = _row("131")
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])

    assert row["department"] == "스포츠헬스케어학과"
    assert row["admission_track"] == "면접"
    assert row["quota"] == "0"
    assert raw["정원"] == "0"
    assert score_logic["calculation_readiness"] == "not_in_2027_official_guide"
    assert score_logic["calculation_scope"] == "do_not_calculate_absent_row"
    assert practical["no_practical"] is True
    assert "면접 열은 공란" in practical["events_empty_reason"]


if __name__ == "__main__":
    test_daegu_hakjong_quotas_match_official_pdf_direct_reading()
    test_daegu_hakjong_tracks_are_not_auto_calculated()
    test_daegu_official_source_hashes_are_preserved()
    test_daegu_top_level_official_source_hashes_are_synced()
    test_daegu_sports_leisure_practical_events_are_present()
    test_daegu_absent_interview_track_is_guarded_from_calculation()
    print("daegu_formula_tests_ok")
