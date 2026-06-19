from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/강남대학교/2027_강남대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__강남대학교__2027_강남대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/강남대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/강남대학교.txt")
OFFICIAL_PDF_SHA256 = "00742da97d4749fdee30ba581e34ab6a3e519e85e0e3f5ab6a2d9d9e478f2fb3"
OFFICIAL_TEXT_SHA256 = "d81a11ab41aa527fc686d8edce314deba4f883e48c8d1ad3382d77d350b48e6a"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.school_info_json, c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='5'
    """
    return dict(con.execute(query).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _perfect_transcript():
    rows = []
    groups = ["국어", "수학", "영어", "사회", "과학", "한국사"]
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    for idx in range(20):
        grade, semester = terms[idx % len(terms)]
        group = groups[idx % len(groups)]
        rows.append(Subject(grade, semester, group, f"{group}{idx}", 1, 1))
    rows.append(Subject(3, 2, "국어", "제외3학년2학기", 1, 1))
    return rows


def test_kangnam_active_sources_match_official_fetch():
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_kangnam_top_level_official_source_hashes_are_synced():
    row = _row()
    score_logic = _json(row["score_logic_json"])
    school_info = _json(row["school_info_json"])
    assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
    assert score_logic["source_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert score_logic["source_text_sha256"] == OFFICIAL_TEXT_SHA256
    assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_kangnam_perfect_record_and_practical_total():
    result = calculate(_row(), _perfect_transcript(), {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "KANGNAM_2027_PE_PRACTICAL_RECORD20_PRACTICAL80_TOP20"


def test_kangnam_graduate_context_includes_grade3_semester2():
    subjects = [Subject(3, 1, "국어", f"졸업예정저점{idx}", 1, 9) for idx in range(20)]
    subjects.append(Subject(3, 2, "국어", "졸업자추가고점", 1, 1))

    current = calculate(_row(), subjects, {})
    graduate = calculate(_row(), subjects, {"is_graduate": True})

    assert current.record_score == 0.0
    assert graduate.record_score == 10.0
    assert graduate.full_practical_total == 810.0
    assert any(item["subject"] == "졸업자추가고점" for item in graduate.selected_subjects)


def test_kangnam_current_db_matches_final_official_guide():
    row = _row()
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])
    calc_test = _json(row["calculation_test_json"])
    normalization = _json(row["normalization_status_json"])
    assert raw["정원"] == "25"
    assert raw["2단계내신"] == "20"
    assert raw["2단계실기"] == "80"
    assert raw["N학년비율"] == "3-1"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
        "200.0",
        "198.0",
        "196.0",
        "194.0",
        "192.0",
        "190.0",
        "170.0",
        "100.0",
        "0.0",
    ]
    assert score_logic["stage_weights"]["stage2_record"] == "20"
    assert score_logic["stage_weights"]["stage2_practical"] == "80"
    assert score_logic["semester_weights"]["N학년"] == "3-1"
    assert score_logic["semester_weights"]["졸업생"] == "전학년"
    assert score_logic["grade_points"]["9"] == "0.0"
    assert [event["name"] for event in practical["events"]] == [
        "10m 왕복달리기",
        "제자리 멀리뛰기",
        "메디신볼 던지기",
        "사이드스텝",
    ]
    assert practical["practical_full_score"] == "800"
    assert practical["first_deduction"] == "10"
    assert calc_test["status"] == "plugin_ready"
    assert calc_test["plugin_self_check_queue_status"] == "plugin_ready"
    assert calc_test["source_pdf_rel_path"] == "source_files/pdfs_official/강남대학교/2027_강남대학교_수시모집요강.pdf"
    assert normalization["missing_final_susi_guide"] is False
    assert normalization["needs_formula_verification"] is False
    assert normalization["status"] == "plugin_ready"


if __name__ == "__main__":
    for test in [
        test_kangnam_active_sources_match_official_fetch,
        test_kangnam_top_level_official_source_hashes_are_synced,
        test_kangnam_perfect_record_and_practical_total,
        test_kangnam_current_db_matches_final_official_guide,
    ]:
        test()
    print("kangnam_formula_tests_ok")
