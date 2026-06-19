from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/강원대학교/2027_강원대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__강원대학교__2027_강원대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/강원대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/강원대학교.txt")
OFFICIAL_PDF_SHA256 = "b1e00b19aa80203252ab89c6d54f57025d44108dc1a7d95b3e99c914b9210095"
OFFICIAL_TEXT_SHA256 = "df44a3e9388134c2fa7cd12f28b247050b8383c01c0e740b402f4babd4d104e5"
SOURCE_ROWS = ["6", "7", "8"]


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.admission_meta_json, c.score_logic_json,
               c.school_info_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json_field(row, field):
    return json.loads(row[field])


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects():
    return [
        Subject(1, 1, "국어", "국어", 3, 1),
        Subject(1, 1, "영어", "영어", 3, 1),
        Subject(1, 1, "체육", "체육", 3, 1),
        Subject(1, 1, "사회", "사회", 3, 1),
        Subject(1, 1, "한국사", "한국사", 3, 1),
    ]


def test_kangwon_official_source_pdf_is_latest_2027_susi():
    row = _row(8)
    pdf_path = Path(row["pdf_rel_path"])
    text_path = Path(row["text_path"])

    assert row["source_status"] == "official_pdf_codex_verified"
    assert pdf_path.as_posix() == "source_files/pdfs_official/강원대학교/2027_강원대학교_수시모집요강.pdf"
    assert pdf_path == PDF_PATH
    assert text_path == TEXT_PATH.resolve()
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(pdf_path) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(text_path) == OFFICIAL_TEXT_SHA256


def test_kangwon_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json_field(row, "score_logic_json")
        school_info = _json_field(row, "school_info_json")
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_kangwon_practical_excellence_quota_and_grade_points_match_official_guide():
    expected = {
        7: ("스포츠과학과", "11", ""),
        8: ("체육교육과", "6", "O"),
    }
    grade_points = {
        "1": "1000",
        "2": "970",
        "3": "940",
        "4": "910",
        "5": "880",
        "6": "850",
        "7": "820",
        "8": "790",
        "9": "280",
    }

    for uid, (department, quota, minimum_csat) in expected.items():
        row = _row(uid)
        raw = _json_field(row, "raw_json")
        meta = _json_field(row, "admission_meta_json")
        score_logic = _json_field(row, "score_logic_json")
        school_info = _json_field(row, "school_info_json")

        assert row["department"] == department
        assert row["admission_track"] == "실기우수자"
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert meta["quota"] == quota
        assert raw["7등급점수"] == "820"
        assert raw["8등급점수"] == "790"
        assert score_logic["grade_points"] == grade_points
        assert score_logic["stage_scores"]["student_record_full"] == 1000.0
        assert score_logic["stage_scores"]["practical_full"] == 600.0
        assert school_info["department_current"] == department
        assert raw["수능최저"] == minimum_csat


def test_kangwon_absent_legacy_physical_education_row_is_not_calculated():
    row = _row(6)
    raw = _json_field(row, "raw_json")
    meta = _json_field(row, "admission_meta_json")
    score_logic = _json_field(row, "score_logic_json")
    result = calculate(row, _subjects(), {})

    assert row["department"] == "체육학과"
    assert row["admission_track"] == "실기 일반"
    assert row["source_status"] == "not_in_2027_official_guide"
    assert row["quota"] == "0"
    assert raw["정원"] == "0"
    assert meta["active_in_2027_official_guide"] is False
    assert score_logic["calculation_readiness"] == "not_in_2027_official_guide"
    assert result.status == "non_calculation_track"
    assert result.formula_key == "KANGWON_2027_NOT_IN_OFFICIAL_GUIDE"


def test_kangwon_formula_calculates_perfect_practical_excellence_score():
    result = calculate(_row(8), _subjects(), {})

    assert result.status == "ready"
    assert result.formula_key == "KANGWON_2027_CHUNCHEON_PRACTICAL_RECORD1000_PRACTICAL600"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1600.0


def test_kangwon_school_violence_measure_4_deducts_five_percent_from_total():
    result = calculate(_row(8), _subjects(), {"school_violence_measure": 4})

    assert result.record_score == 1000.0
    assert result.full_practical_total == 1520.0
    assert result.selected_subjects[-1]["category"] == "학교폭력"
    assert result.selected_subjects[-1]["deduction_rate"] == 0.05


def test_kangwon_school_violence_measure_3_has_no_deduction():
    result = calculate(_row(8), _subjects(), {"school_violence_measure": 3})

    assert result.full_practical_total == 1600.0
