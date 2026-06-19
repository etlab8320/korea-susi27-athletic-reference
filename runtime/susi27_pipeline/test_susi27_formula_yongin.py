import hashlib
import json
from pathlib import Path
import sqlite3

from dataclasses import dataclass

import pytest

from susi27_university_formula_plugins import calculate


EXPECTED_OFFICIAL_PDF_SHA256 = "72ad671dfa1130f1e3d8225cc3b26fd6abeebdf8b2816553f80bef999f58d0ec"
EXPECTED_OFFICIAL_TEXT_SHA256 = "f8b773b68be7b00873110395498bd5f3a856f0b7f008eb6019c9e7de34d6d8c3"
PRACTICAL_FORMULA_KEY = "YIU_2027_ARTSPORT_TOP3_PER_GRADE_DISTINCT_COURSE_RECORD30_FITNESS70"
TEACHER_PRACTICAL_FORMULA_KEY = "YIU_2027_TEACHER_TOP4_PER_GRADE_DISTINCT_COURSE_RECORD30_FITNESS70"
RECORD100_FORMULA_KEY = "YIU_2027_ARTSPORT_TOP3_PER_GRADE_DISTINCT_COURSE_RECORD100"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, c.admission_meta_json, c.eligibility_json,
               c.score_logic_json, c.school_info_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json_field(row, field):
    return json.loads(row[field])


def _perfect_subjects():
    rows = []
    for grade in (1, 2, 3):
        for group in ("국어", "영어", "수학"):
            rows.append(Subject(grade, 1, group, f"{group}{grade}", 3, 1))
    return rows


def _teacher_perfect_subjects():
    rows = []
    for grade in (1, 2, 3):
        for group in ("국어", "영어", "수학", "사회"):
            rows.append(Subject(grade, 1, group, f"{group}{grade}", 3, 1))
    return rows


def test_yongin_official_source_pdf_is_canonical_2027_susi():
    row = _row(275)
    pdf_path = Path(row["pdf_rel_path"])

    assert pdf_path.as_posix() == "source_files/pdfs_official/용인대학교/2027_용인대학교_수시모집요강.pdf"
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == EXPECTED_OFFICIAL_PDF_SHA256
    text_path = Path(row["text_path"])
    assert hashlib.sha256(text_path.read_bytes()).hexdigest() == EXPECTED_OFFICIAL_TEXT_SHA256


def test_yongin_rural_sports_leisure_excludes_exam_and_sports_high_school():
    row = _row(275)
    raw = _json_field(row, "raw_json")
    eligibility = _json_field(row, "eligibility_json")

    assert row["admission_track"] == "농어촌학생특별전형"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["special_purpose_high_school"] == "X"
    assert eligibility["normalized"]["검정고시"] is False
    assert eligibility["normalized"]["체육고"] is False
    assert eligibility["normalized"]["특목고"] is False


def test_yongin_rural_physical_education_matches_official_guide():
    row = _row(281)
    raw = _json_field(row, "raw_json")
    eligibility = _json_field(row, "eligibility_json")

    assert row["department"] == "체육학과"
    assert row["admission_track"] == "농어촌학생특별전형"
    assert row["quota"] == "3"
    assert raw["정원"] == "3"
    assert raw["실기1감점수"] == "5"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["special_purpose_high_school"] == "X"


def test_yongin_general_sports_leisure_excludes_extra_subjects():
    row = _row(276)
    raw = _json_field(row, "raw_json")
    score_logic = _json_field(row, "score_logic_json")

    assert row["admission_track"] == "실기실적 일반"
    assert raw["기타과목반영"] == "X"
    assert score_logic["subject_flags"]["기타"] == "X"


def test_yongin_autonomous_track_name_and_subject_rules_match_official_guide():
    row = _row(292)
    raw = _json_field(row, "raw_json")
    eligibility = _json_field(row, "eligibility_json")
    score_logic = _json_field(row, "score_logic_json")
    school_info = _json_field(row, "school_info_json")

    assert row["admission_track"] == "자율전공 특별전형"
    assert raw["전형명"] == "자율전공 특별전형"
    assert raw["검정고시"] == "X"
    assert raw["기타과목반영"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["normalized"]["검정고시"] is False
    assert score_logic["subject_flags"]["기타"] == "X"
    assert school_info["admission_track_current"] == "자율전공 특별전형"
    assert school_info["department_rename"]["admission_track_2027"] == "자율전공 특별전형"
    assert school_info["department_rename"]["admission_track_original"] == "자율전공 특별전형"


def test_yongin_practical_rows_use_official_formula_and_no_csat_minimum():
    expected_cases = {
        274: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        275: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        276: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        280: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        281: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        282: (PRACTICAL_FORMULA_KEY, _perfect_subjects()),
        283: (TEACHER_PRACTICAL_FORMULA_KEY, _teacher_perfect_subjects()),
        284: (TEACHER_PRACTICAL_FORMULA_KEY, _teacher_perfect_subjects()),
    }
    for uid, (expected_formula_key, subjects) in expected_cases.items():
        row = _row(uid)
        raw = _json_field(row, "raw_json")
        score_logic = _json_field(row, "score_logic_json")
        meta = _json_field(row, "admission_meta_json")
        eligibility = _json_field(row, "eligibility_json")
        result = calculate(row, subjects, {})

        assert result.status == "ready"
        assert result.formula_key == expected_formula_key
        assert result.record_score == pytest.approx(150.0)
        assert result.record_full_score == pytest.approx(150.0)
        assert result.practical_full_score == pytest.approx(350.0)
        assert result.full_practical_total == pytest.approx(500.0)
        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["formula_key"] == expected_formula_key
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_yongin_record100_rows_are_calculation_tracks():
    for uid in (290, 291, 292, 294):
        row = _row(uid)
        score_logic = _json_field(row, "score_logic_json")
        result = calculate(row, _perfect_subjects(), {})

        assert result.status == "ready"
        assert result.formula_key == RECORD100_FORMULA_KEY
        assert result.record_score == pytest.approx(500.0)
        assert result.record_full_score == pytest.approx(500.0)
        assert result.practical_full_score == pytest.approx(0.0)
        assert result.full_practical_total == pytest.approx(500.0)
        assert score_logic["calculation_readiness"] == "ready_for_sample_calculation"
        assert "non_calculation_reason" not in score_logic


def test_yongin_practical_events_and_school_violence_sum_deduction():
    result = calculate(
        _row(276),
        _perfect_subjects(),
        {"practical_event_scores": [170, 165], "school_violence_measures": [4, 8]},
    )

    assert result.status == "ready"
    assert result.record_score == pytest.approx(150.0)
    assert result.practical_full_score == pytest.approx(335.0)
    assert result.full_practical_total == pytest.approx(425.0)


def test_yongin_graduate_context_can_include_grade3_semester2():
    subjects = _perfect_subjects()
    subjects.append(Subject(3, 2, "사회", "사회3-2", 3, 1))
    subjects.append(Subject(3, 1, "수학", "수학낮은점수", 3, 9))

    result = calculate(_row(290), subjects, {"include_grade3_semester2": True})

    assert result.status == "ready"
    selected_grade3 = {item["subject"] for item in result.selected_subjects if item["grade"] == 3}
    assert "사회3-2" in selected_grade3
    assert "수학낮은점수" not in selected_grade3


def test_yongin_practical_graduate_context_can_include_grade3_semester2():
    subjects = []
    for grade in (1, 2):
        for group in ("국어", "영어", "수학"):
            subjects.append(Subject(grade, 1, group, f"{group}{grade}", 3, 1))
    subjects.extend([
        Subject(3, 1, "국어", "국어3", 3, 1),
        Subject(3, 1, "영어", "영어3", 3, 1),
        Subject(3, 1, "수학", "실기졸업예정저점", 3, 9),
    ])
    subjects.append(Subject(3, 2, "사회", "실기졸업자3-2고점", 3, 1))

    result = calculate(_row(276), subjects, {"include_grade3_semester2": True})

    assert result.status == "ready"
    selected_grade3 = {item["subject"] for item in result.selected_subjects if item.get("grade") == 3}
    assert "실기졸업자3-2고점" in selected_grade3
    assert "실기졸업예정저점" not in selected_grade3
