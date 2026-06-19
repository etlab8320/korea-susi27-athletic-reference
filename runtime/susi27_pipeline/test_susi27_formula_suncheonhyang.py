from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/순천향대학교/2027_순천향대학교_수시모집요강.pdf")
OFFICIAL_PDF_SHA256 = "69c038bb453df079bab35cfada698c07ba74e4ccec248ad68454ea06106231e0"
OFFICIAL_SPORTS_MEDICINE = "헬스케어서비스스쿨(스포츠의학전공)"
SPORTS_MEDICINE_MINIMUM_CSAT = "국어, 수학, 영어 중 우수 1개 영역 3등급 이내"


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
    grade_scale: object = None


def _row(uid):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, q.status q_status, q.reason q_reason,
                   c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.calculation_test_json,
                   c.normalization_status_json, c.department_rename_json,
                   c.admission_meta_json, c.eligibility_json
              from db_university_rows d
              left join rule_extraction_queue q using(university_id)
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects(rank_grade=1, include_career=True):
    subjects = [
        Subject(1, 1, "국어", "국어", rank_grade=rank_grade),
        Subject(1, 2, "영어", "영어", rank_grade=rank_grade),
        Subject(2, 1, "수학", "수학", rank_grade=rank_grade),
        Subject(2, 2, "사회", "사회", rank_grade=rank_grade),
        Subject(3, 1, "과학", "과학", rank_grade=rank_grade),
        Subject(1, 1, "한국사", "한국사", rank_grade=rank_grade),
    ]
    if include_career:
        subjects.extend([
            Subject(2, 1, "국어", "심화국어", 5, None, "A"),
            Subject(2, 2, "영어", "영어권문화", 5, None, "A"),
        ])
    return subjects


def test_suncheonhyang_official_pdf_hash_is_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256


def test_suncheonhyang_current_db_matches_official_subject_and_rename_rules():
    for uid in [257, 259]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        assert raw["기타과목반영"] == "X"
        assert score_logic["subject_flags"]["기타"] == "X"
        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}

    for uid in [260, 267]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        rename = _json(row, "department_rename_json")
        assert row["department"] == OFFICIAL_SPORTS_MEDICINE
        assert raw["학과명"] == OFFICIAL_SPORTS_MEDICINE
        assert rename["normalized_name"] == OFFICIAL_SPORTS_MEDICINE

    not_in = _row(260)
    raw = _json(not_in, "raw_json")
    score_logic = _json(not_in, "score_logic_json")
    assert not_in["quota"] == "0"
    assert not_in["source_status"] == "not_in_2027_official_guide"
    assert raw["정원"] == "0"
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
    assert score_logic["grade_points"] == {}
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}

    course = _row(267)
    raw = _json(course, "raw_json")
    score_logic = _json(course, "score_logic_json")
    admission_meta = _json(course, "admission_meta_json")
    eligibility = _json(course, "eligibility_json")
    assert course["admission_track"] == "교과우수자"
    assert course["q_status"] == "plugin_ready"
    assert raw["전형명"] == "교과우수자"
    assert raw["수능최저"] == "O"
    assert raw["최저기준"] == SPORTS_MEDICINE_MINIMUM_CSAT
    assert raw["2단계내신"] == "100"
    assert raw["2단계실기"] == ""
    assert raw["내신교과"] == "100"
    assert score_logic["formula_key"] == "SCH_2027_COURSE_EXCELLENCE_RECORD1000"
    assert score_logic["minimum_csat"]["has_minimum"] is True
    assert score_logic["minimum_csat"]["detail"] == SPORTS_MEDICINE_MINIMUM_CSAT
    assert admission_meta["minimum_csat"]["has_minimum"] is True
    assert admission_meta["minimum_csat"]["detail"] == SPORTS_MEDICINE_MINIMUM_CSAT
    assert eligibility["minimum_csat"]["has_minimum"] is True
    assert eligibility["minimum_csat"]["detail"] == SPORTS_MEDICINE_MINIMUM_CSAT

    document = _row(266)
    raw = _json(document, "raw_json")
    score_logic = _json(document, "score_logic_json")
    admission_meta = _json(document, "admission_meta_json")
    eligibility = _json(document, "eligibility_json")
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_suncheonhyang_practical_track_scores_record300_practical700():
    result = calculate(_row(257), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "SCH_2027_PRACTICAL_RECORD30_PRACTICAL70"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_suncheonhyang_second_grade_uses_t_times3_formula():
    result = calculate(_row(257), _subjects(rank_grade=2, include_career=False), {})
    assert result.record_score == 294.0
    assert result.full_practical_total == 994.0


def test_suncheonhyang_no_career_uses_official_u_thresholds():
    grade3 = calculate(_row(257), _subjects(rank_grade=3, include_career=False), {})
    grade5 = calculate(_row(257), _subjects(rank_grade=5, include_career=False), {})
    assert grade3.record_score == 288.0
    assert grade5.record_score == 275.85


def test_suncheonhyang_five_grade_scale_uses_2022_curriculum_table():
    result = calculate(_row(257), [Subject(1, 1, "국어", "5등급제국어", 5, 5, None, None, 5)], {})
    assert result.status == "ready"
    assert result.record_score == 240.0


def test_suncheonhyang_sports_medicine_course_excellence_scores_record1000():
    result = calculate(_row(267), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "SCH_2027_COURSE_EXCELLENCE_RECORD1000"
    assert result.admission_track == "교과우수자"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_suncheonhyang_course_excellence_uses_t_times10_formula():
    result = calculate(_row(267), _subjects(rank_grade=2, include_career=False), {})
    assert result.record_score == 980.0
    assert result.full_practical_total == 980.0


def test_suncheonhyang_custom_practical_score_is_used():
    result = calculate(_row(259), _subjects(), {"practical_score": 650})
    assert result.record_score == 300.0
    assert result.full_practical_total == 950.0


def test_suncheonhyang_school_violence_uses_highest_measure_only():
    result = calculate(_row(259), _subjects(), {"school_violence_measures": [1, 8]})
    assert result.full_practical_total == 997.0


def test_suncheonhyang_general_student_is_document_non_calculation():
    result = calculate(_row(266), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SCH_2027_STUDENT_COMPREHENSIVE_DOCUMENT100_NON_CALCULATION"


def test_suncheonhyang_sports_medicine_practical_is_not_in_official_guide():
    result = calculate(_row(260), _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "SCH_2027_SPORTS_MEDICINE_NOT_IN_OFFICIAL_PRACTICAL_GUIDE"
    assert result.department == OFFICIAL_SPORTS_MEDICINE


if __name__ == "__main__":
    for test in [
        test_suncheonhyang_official_pdf_hash_is_locked,
        test_suncheonhyang_current_db_matches_official_subject_and_rename_rules,
        test_suncheonhyang_practical_track_scores_record300_practical700,
        test_suncheonhyang_second_grade_uses_t_times3_formula,
        test_suncheonhyang_no_career_uses_official_u_thresholds,
        test_suncheonhyang_five_grade_scale_uses_2022_curriculum_table,
        test_suncheonhyang_sports_medicine_course_excellence_scores_record1000,
        test_suncheonhyang_course_excellence_uses_t_times10_formula,
        test_suncheonhyang_custom_practical_score_is_used,
        test_suncheonhyang_school_violence_uses_highest_measure_only,
        test_suncheonhyang_general_student_is_document_non_calculation,
        test_suncheonhyang_sports_medicine_practical_is_not_in_official_guide,
    ]:
        test()
    print("suncheonhyang_formula_tests_ok")
