from dataclasses import dataclass
import hashlib
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "d91bac0bf9962edf20b61c662efd4166d7f4d3b69393ffe165a1c6b32bbe2eb9"
OFFICIAL_TEXT_SHA256 = "ba50875235e53d983be96abdada6eb35803ad7f53a703b28d4ebbebee7bf514c"
OFFICIAL_GRADE_POINTS = {
    "1": "200",
    "2": "180",
    "3": "160",
    "4": "140",
    "5": "120",
    "6": "100",
    "7": "80",
    "8": "60",
    "9": "40",
}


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
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='253'
    """
    return dict(con.execute(query).fetchone())


def _subjects(grades):
    categories = ["국어", "영어", "수학", "사회", "과학", "기술・가정/제2외국어/한문/교양"]
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    rows = []
    for index, grade in enumerate(grades):
        school_grade, semester = terms[index % len(terms)]
        rows.append(Subject(school_grade, semester, categories[index % len(categories)], f"과목{index}", 1, grade))
    return rows


def test_semyung_full_score_default_practical():
    result = calculate(_row(), _subjects([1] * 10), {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "SEMYUNG_2027_LIFE_SPORTS_RECORD200_PRACTICAL800"


def test_semyung_official_source_and_verify3_contract():
    with open("source_files/pdfs_official/세명대학교/2027_세명대학교_수시모집요강.pdf", "rb") as pdf_file:
        assert hashlib.sha256(pdf_file.read()).hexdigest() == OFFICIAL_PDF_SHA256
    with open("texts/pdfs_official__세명대학교__2027_세명대학교_수시모집요강.txt", "rb") as text_file:
        assert hashlib.sha256(text_file.read()).hexdigest() == OFFICIAL_TEXT_SHA256
    row = _row()
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    admission_meta = json.loads(row["admission_meta_json"])
    eligibility = json.loads(row["eligibility_json"])
    practical = json.loads(row["practical_events_json"])
    calculation_test = json.loads(row["calculation_test_json"])
    assert row["admission_track"] == "일반전형"
    assert row["quota"] == "20"
    assert raw["전형명"] == "일반전형"
    assert raw["정원"] == "20"
    assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert raw["formula_key"] == "SEMYUNG_2027_LIFE_SPORTS_RECORD200_PRACTICAL800"
    assert score_logic["formula_key"] == "SEMYUNG_2027_LIFE_SPORTS_RECORD200_PRACTICAL800"
    for grade, score in OFFICIAL_GRADE_POINTS.items():
        assert raw[f"{grade}등급점수"] == score
    assert raw["실기만점"] == "800"
    assert score_logic["grade_points"] == OFFICIAL_GRADE_POINTS
    assert practical["practical_full_score"] == "800"
    assert calculation_test["sample_output"]["record_score"] == "200"
    assert calculation_test["sample_output"]["practical_score"] == "800"
    assert calculation_test["plugin_record_score"] == 200.0
    assert calculation_test["plugin_practical_full_score"] == 800.0


def test_semyung_selects_best_10_without_credit_weight_and_fills_missing():
    subjects = _subjects([1, 2, 3, 4, 5, 6, 7, 8])
    subjects.append(Subject(1, 1, "국어", "큰학점9등급", 99, 9))
    subjects.append(Subject(1, 1, "체육", "체육미반영", 1, 1))
    result = calculate(_row(), subjects, {"practical_score": 0})
    assert result.status == "ready"
    assert result.reflected_average_grade == 5.4
    assert result.record_score == 112.0
    assert result.full_practical_total == 112.0
    assert len(result.selected_subjects) == 10


def test_semyung_ignores_achievement_subjects_and_includes_korean_history_as_social():
    subjects = [
        Subject(1, 1, "한국사", "한국사", 1, 1),
        Subject(1, 1, "과학", "진로과학", 1, None, "A"),
    ]
    result = calculate(_row(), subjects, {"practical_event_scores": [270, 270, 260]})
    assert result.status == "ready"
    assert result.record_score == 56.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 856.0
    assert result.selected_subjects[0]["category"] == "사회"
    assert result.warnings == ["석차등급 없는 과목 미반영: 1-1 진로과학(A)"]


def test_semyung_school_violence_uses_highest_measure_only():
    result = calculate(_row(), _subjects([1] * 10), {"school_violence_measures": [4, 6, 9]})
    assert result.status == "ready"
    assert result.full_practical_total == 800.0


def test_semyung_practical_absent_is_ineligible():
    result = calculate(_row(), _subjects([1] * 10), {"practical_absent": True})
    assert result.status == "practical_absent_ineligible"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_semyung_full_score_default_practical,
        test_semyung_official_source_and_verify3_contract,
        test_semyung_selects_best_10_without_credit_weight_and_fills_missing,
        test_semyung_ignores_achievement_subjects_and_includes_korean_history_as_social,
        test_semyung_school_violence_uses_highest_measure_only,
        test_semyung_practical_absent_is_ineligible,
    ]:
        test()
    print("semyung_formula_tests_ok")
