from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate

OFFICIAL_PDF_SHA256 = "a73920486fbc5aee0e37a8e44ef188d04f92381518e8af6761a9328546fdfc7d"
OFFICIAL_TEXT_SHA256 = "02a064517980bb641164abd0b7d5f1b78a98a8ae6cfae3cde6d1146dd38d6e0e"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 5.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(value):
    return json.loads(value)


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1, credit=5.0, include_career=True):
    subjects = []
    for group in ["국어", "영어", "수학", "사회"]:
        for number in range(3):
            subjects.append(Subject(1 + number // 2, 1 + number % 2, group, f"{group}{number + 1}", credit, rank_grade))
    if include_career:
        subjects.extend([
            Subject(2, 1, "국어", "심화국어", credit, None, "A"),
            Subject(2, 2, "영어", "영어권문화", credit, None, "A"),
            Subject(3, 1, "사회", "사회문제탐구", credit, None, "A"),
        ])
    return subjects


def test_knut_sports_industry_uses_record300_practical700():
    result = calculate(_row(339), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "KNUT_2027_OFFICIAL_RECORD_PRACTICAL_TOP_SUBJECTS"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_knut_sports_medicine_uses_record600_practical400():
    result = calculate(_row(341), _subjects(), {})
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 1000.0


def test_knut_sports_medicine_grade_points_metadata_uses_record600_scale():
    score_logic = _json(_row(341)["score_logic_json"])
    assert score_logic["grade_conversion_points"]["1"] == "100"
    assert score_logic["grade_points"]["1"] == "600.0"
    assert score_logic["grade_points"]["9"] == "360.0"
    assert "B=6" in score_logic["grade_points_scale_note"]


def test_knut_second_grade_scales_by_b_value():
    industry = calculate(_row(339), _subjects(2, include_career=False), {})
    medicine = calculate(_row(341), _subjects(2, include_career=False), {})
    assert industry.record_score == 285.0
    assert industry.full_practical_total == 985.0
    assert medicine.record_score == 570.0
    assert medicine.full_practical_total == 970.0


def test_knut_custom_practical_score_is_used():
    result = calculate(_row(340), _subjects(), {"practical_score": 650})
    assert result.record_score == 300.0
    assert result.full_practical_total == 950.0


def test_knut_current_students_stop_at_3_1_and_graduates_include_3_2():
    subjects = []
    for group in ["국어", "영어", "수학", "사회"]:
        subjects.extend([
            Subject(1, 1, group, f"{group}1", 5, 1),
            Subject(2, 1, group, f"{group}2", 5, 1),
            Subject(3, 2, group, f"{group}졸업반영", 5, 9),
        ])
    current = calculate(_row(339), subjects, {})
    graduate = calculate(_row(339), subjects, {"include_grade3_semester2": True})

    assert current.record_score == 300.0
    assert current.full_practical_total == 1000.0
    assert graduate.record_score == 260.0
    assert graduate.full_practical_total == 960.0


def test_knut_practical_absent_is_ineligible():
    result = calculate(_row(339), _subjects(), {"practical_absent": True})
    assert result.status == "knut_practical_absent_ineligible"
    assert result.full_practical_total is None


def test_knut_school_violence_deducts_before_b_multiplier():
    result = calculate(_row(339), _subjects(), {"school_violence_measure": 8})
    assert result.record_score == 276.0
    assert result.full_practical_total == 976.0


def test_knut_official_source_hashes_are_locked():
    active_pdf = "source_files/pdfs_official/한국교통대학교/2027_한국교통대학교_수시모집요강.pdf"
    fetched_pdf = "verify_27_audit/fetched_pdfs/한국교통대학교.pdf"
    active_text = "texts/pdfs_official__한국교통대학교__2027_한국교통대학교_수시모집요강.txt"
    fetched_text = "verify_27_audit/fetched_pdfs/한국교통대학교.txt"
    assert _sha256(active_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(fetched_pdf) == OFFICIAL_PDF_SHA256
    assert _sha256(active_text) == OFFICIAL_TEXT_SHA256
    assert _sha256(fetched_text) == OFFICIAL_TEXT_SHA256


def test_knut_regional_tracks_reject_qualification_exam_applicants():
    for uid in [340, 342]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        eligibility = _json(row["eligibility_json"])
        assert "지역인재" in row["admission_track"]
        assert raw["검정고시"] == "X"
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["normalized"]["검정고시"] is False
        assert "지역인재" in eligibility["basis"]


def test_knut_practical_first_deductions_match_official_tables():
    industry = _json(_row(339)["practical_events_json"])
    medicine = _json(_row(341)["practical_events_json"])
    assert [(event["name"], event["points"], event["first_deduction"]) for event in industry["events"]] == [
        ("제자리멀리뛰기", "250", "8"),
        ("20m 왕복달리기", "250", "8"),
        ("윗몸일으키기", "200", "4"),
    ]
    assert [(event["name"], event["points"], event["first_deduction"]) for event in medicine["events"]] == [
        ("제자리멀리뛰기", "150", "4"),
        ("20m 왕복달리기", "150", "4"),
        ("윗몸일으키기", "100", "2"),
    ]


if __name__ == "__main__":
    for test in [
        test_knut_sports_industry_uses_record300_practical700,
        test_knut_sports_medicine_uses_record600_practical400,
        test_knut_sports_medicine_grade_points_metadata_uses_record600_scale,
        test_knut_second_grade_scales_by_b_value,
        test_knut_custom_practical_score_is_used,
        test_knut_current_students_stop_at_3_1_and_graduates_include_3_2,
        test_knut_practical_absent_is_ineligible,
        test_knut_school_violence_deducts_before_b_multiplier,
        test_knut_official_source_hashes_are_locked,
        test_knut_regional_tracks_reject_qualification_exam_applicants,
        test_knut_practical_first_deductions_match_official_tables,
    ]:
        test()
    print("knut_formula_tests_ok")
