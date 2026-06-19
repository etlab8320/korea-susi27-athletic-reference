from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/경기대학교/2027_경기대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__경기대학교__2027_경기대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/경기대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/경기대학교.txt")
OFFICIAL_PDF_SHA256 = "3efd27b57fddd7f0e2b08100d47783f6bbd2167eb0a1be36a7c3f77cb4844f3e"
OFFICIAL_TEXT_SHA256 = "0b497e63c243b453f509a27b817e9392bac7c544b59b0e5a34b7d2a29d875a06"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


def _row(university_id="16"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.eligibility_json, c.school_info_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    row = con.execute(query, (university_id,)).fetchone()
    if row is not None:
        return dict(row)
    fallback = con.execute(
        """
        select university_id, university, department, admission_track,
               score_logic_json, attendance_logic_json, practical_events_json,
               calculation_test_json, eligibility_json, school_info_json,
               normalization_status_json
          from susi_calculation_rules
         where university_id=?
        """,
        (university_id,),
    ).fetchone()
    return dict(fallback)


def _subjects(rank_grade=1, career="A"):
    groups = ["국어", "수학", "영어", "사회", "과학", "한국사"]
    subjects = [Subject(1, (index % 2) + 1, groups[index % 6], f"일반{index}", rank_grade=rank_grade) for index in range(6)]
    if career:
        subjects.append(Subject(2, 1, "진로선택", "진로", 2.0, None, career))
    return subjects


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_kyonggi_official_source_hashes_are_locked():
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_kyonggi_top_level_official_source_hashes_are_synced():
    row = _row()
    score_logic = json.loads(row["score_logic_json"])
    school_info = json.loads(row["school_info_json"])
    assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
    assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
    assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_kyonggi_current_db_matches_official_2027_susi_claims():
    row = _row()
    raw = json.loads(row["raw_json"])
    eligibility = json.loads(row["eligibility_json"])
    normalized = eligibility["normalized"]

    assert row["department"] == "스포츠과학부"
    assert row["admission_track"] == "체육실기우수자"
    assert row["quota"] == "20"
    assert raw["전형명"] == "체육실기우수자"
    assert raw["정원"] == "20"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert raw["특성화고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["special_purpose_high_school"] == "X"
    assert eligibility["specialized_vocational_high_school"] == "X"
    assert normalized["검정고시"] is False
    assert normalized["체육고"] is False
    assert normalized["특목고"] is False
    assert normalized["특성화고"] is False
    assert raw["실기1감점수"] == "0.933333"
    assert raw["N학년비율"] == "3-1"


def test_kyonggi_sports_science_full_score():
    result = calculate(_row(), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 30.0
    assert result.record_full_score == 30.0
    assert result.practical_full_score == 70.0
    assert result.full_practical_total == 100.0
    assert result.formula_key == "KYONGGI_2027_OFFICIAL_SPORTS_SCIENCE_RECORD30_PRACTICAL70"


def test_kyonggi_pe_department_full_score():
    result = calculate(_row("418"), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 40.0
    assert result.record_full_score == 40.0
    assert result.practical_full_score == 60.0
    assert result.full_practical_total == 100.0
    assert result.formula_key == "KYONGGI_2027_OFFICIAL_PE_DEPT_RECORD40_PRACTICAL60"


def test_kyonggi_pe_department_uses_two_200_point_practical_events():
    result = calculate(_row("418"), _subjects(), {"practical_event_scores": [200, 180, 0]})
    assert result.status == "ready"
    assert result.record_score == 40.0
    assert result.practical_full_score == 60.0
    assert result.full_practical_total == 97.0


def test_kyonggi_grade2_record_uses_official_point_table():
    result = calculate(_row(), _subjects(rank_grade=2, career="B"), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 99.0
    assert result.record_score == 29.7
    assert result.full_practical_total == 99.7


def test_kyonggi_no_career_uses_regular_average_for_career_area():
    result = calculate(_row(), _subjects(rank_grade=4, career=None), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 95.0
    assert result.record_score == 28.5


def test_kyonggi_practical_event_scores_convert_to_70():
    result = calculate(_row(), _subjects(), {"practical_event_scores": [100, 96, 92]})
    assert result.status == "ready"
    assert result.full_practical_total == 97.2


def test_kyonggi_school_violence_uses_highest_measure():
    result = calculate(_row(), _subjects(), {"school_violence_measures": [1, 4]})
    assert result.status == "ready"
    assert result.full_practical_total == 95.0


def test_kyonggi_school_violence_8_or_practical_absent_ineligible():
    violence = calculate(_row(), _subjects(), {"school_violence_measure": 8})
    absent = calculate(_row(), _subjects(), {"practical_absent": True})
    assert violence.status == "kyonggi_school_violence_ineligible"
    assert absent.status == "kyonggi_practical_absent_ineligible"
    assert violence.full_practical_total is None
    assert absent.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_kyonggi_official_source_hashes_are_locked,
        test_kyonggi_top_level_official_source_hashes_are_synced,
        test_kyonggi_current_db_matches_official_2027_susi_claims,
        test_kyonggi_sports_science_full_score,
        test_kyonggi_pe_department_full_score,
        test_kyonggi_pe_department_uses_two_200_point_practical_events,
        test_kyonggi_grade2_record_uses_official_point_table,
        test_kyonggi_no_career_uses_regular_average_for_career_area,
        test_kyonggi_practical_event_scores_convert_to_70,
        test_kyonggi_school_violence_uses_highest_measure,
        test_kyonggi_school_violence_8_or_practical_absent_ineligible,
    ]:
        test()
    print("kyonggi_formula_tests_ok")
