import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "3ba11a81d342ef41807030146b17a29ca373b353d53b897af4c000c3d4e97d8d"
OFFICIAL_TEXT_SHA256 = "acc0ef58e8df300891bd1e635bedeae8002f83e9492d180d80ea8972dbefa230"
INTERVIEW_UIDS = ("328", "330")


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


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_inha_future_talent_interview_stage_multiplier_matches_official_guide():
    for uid in INTERVIEW_UIDS:
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission = json.loads(row["admission_meta_json"])

        assert row["admission_track"] == "인하미래인재(면접)"
        assert raw["1단계배수"] == "3.5"
        assert raw["1단계학생부"] == "100"
        assert raw["2단계기타"] == "70"
        assert raw["2단계면접"] == "30"
        assert score_logic["stage_weights"]["stage1_multiplier"] == "3.5"
        assert score_logic["stage_weights"]["stage1_student_record"] == "100"
        assert score_logic["stage_weights"]["stage2_other"] == "70"
        assert score_logic["stage_weights"]["stage2_interview"] == "30"
        assert admission["stage1"]["multiple"] == "3.5"
        assert "3.5배수" in score_logic["codex_stage_evidence"]


def test_inha_future_talent_interview_is_non_calculation_track():
    for uid in INTERVIEW_UIDS:
        result = calculate(_row(uid), [], {})
        assert result.status == "non_calculation_track"
        assert result.formula_key == "INHA_2027_DOCUMENT_EVALUATION_NON_CALC"
        assert result.record_score is None
        assert any("서류종합평가 100" in evidence for evidence in result.evidence)
        assert any("자동 교과점수 산출 대상이 아님" in warning for warning in result.warnings)


def test_inha_official_source_hashes_are_canonicalized():
    for uid in ("327", "328", "329", "330"):
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])
        school_info = json.loads(row["school_info_json"])

        assert raw["수능최저"] == "미적용"
        assert raw["최저기준"] == "미적용"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}
        assert admission["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "미적용"}
        assert "texts/pdfs_official__인하대학교__2027_인하대학교_수시모집요강.txt" in row["text_path"]
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert _sha256(row["pdf_rel_path"]) == OFFICIAL_PDF_SHA256
        assert _sha256(row["text_path"]) == OFFICIAL_TEXT_SHA256


if __name__ == "__main__":
    test_inha_future_talent_interview_stage_multiplier_matches_official_guide()
    test_inha_future_talent_interview_is_non_calculation_track()
    test_inha_official_source_hashes_are_canonicalized()
    print("inha_formula_tests_ok")
