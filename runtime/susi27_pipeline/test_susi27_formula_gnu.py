from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "e2f8f0b08975ea592f36a5589df3e82e84a511b6f7d0f79897032910723db58d"
OFFICIAL_TEXT_SHA = "1e115fd7c834bdb257bba7ee94ec379afecb2cf5bb3a92f5909766a7598efff9"
GNU_SOURCE_ROWS = ("36", "37")


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    course_type: str = "일반"


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json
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


def _subjects(rank_grade=1, achievement="A", include_career=True):
    rows = [
        Subject(1, 1, "국어", "국어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "영어", "영어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "사회", "통합사회", 3, rank_grade, None, "공통"),
        Subject(1, 1, "과학", "통합과학", 3, rank_grade, None, "공통"),
        Subject(1, 1, "한국사", "한국사", 2, rank_grade, None, "공통"),
        Subject(2, 1, "국어", "문학", 4, rank_grade, None, "일반"),
        Subject(2, 1, "영어", "영어I", 4, rank_grade, None, "일반"),
        Subject(2, 1, "사회", "생활과윤리", 3, rank_grade, None, "일반"),
        Subject(2, 1, "과학", "생명과학I", 3, rank_grade, None, "일반"),
        Subject(2, 2, "국어", "독서", 4, rank_grade, None, "일반"),
        Subject(2, 2, "영어", "영어II", 4, rank_grade, None, "일반"),
        Subject(2, 2, "사회", "사회문화", 3, rank_grade, None, "일반"),
        Subject(2, 2, "과학", "지구과학I", 3, rank_grade, None, "일반"),
        Subject(3, 1, "국어", "화법과작문", 4, rank_grade, None, "일반"),
        Subject(3, 1, "영어", "영어독해", 4, rank_grade, None, "일반"),
        Subject(3, 1, "사회", "윤리와사상", 3, rank_grade, None, "일반"),
        Subject(3, 1, "과학", "생활과과학", 3, rank_grade, None, "일반"),
        Subject(3, 1, "과학", "과학탐구", 8, rank_grade, None, "일반"),
        Subject(3, 1, "수학", "수학과제탐구", 3, 1, None, "일반"),
    ]
    if include_career:
        for category, subject in [("국어", "심화국어"), ("영어", "진로영어"), ("사회", "고전과윤리"), ("과학", "물리II")]:
            rows.extend([Subject(3, 1, category, subject + str(i), 2, None, achievement, "진로") for i in range(3)])
    return rows


def test_gnu_physical_education_record800_practical200():
    result = calculate(_row(36), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "GNU_2027_OFFICIAL_ARTS_PE_RECORD_PRACTICAL"
    assert result.record_score == 800.4
    assert result.record_full_score == 800.0
    assert result.practical_full_score == 200.0
    assert result.full_practical_total == 1000.4


def test_gnu_official_source_hashes_are_locked():
    assert _sha256("source_files/pdfs_official/경상국립대학교/2027_경상국립대학교_수시모집요강.pdf") == OFFICIAL_PDF_SHA
    assert _sha256("verify_27_audit/fetched_pdfs/경상국립대학교.pdf") == OFFICIAL_PDF_SHA
    assert _sha256("texts/pdfs_official__경상국립대학교__2027_경상국립대학교_수시모집요강.txt") == OFFICIAL_TEXT_SHA


def test_gnu_db_rows_are_locked_to_official_source_hashes():
    for uid in GNU_SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row[key])
            assert payload["official_pdf_sha256"] == OFFICIAL_PDF_SHA
            assert payload["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_gnu_current_db_matches_official_department_quota_and_practical_events():
    sports = _row(37)
    raw = _json(sports["raw_json"])
    score_logic = _json(sports["score_logic_json"])
    practical = _json(sports["practical_events_json"])

    assert sports["department"] == "스포츠헬스케어학과"
    assert raw["학과명"] == "스포츠헬스케어학과"
    assert raw["정원"] == "22"
    assert score_logic["stage_weights"]["stage2_record"] == "70"
    assert score_logic["stage_weights"]["stage2_practical"] == "30"
    assert score_logic["minimum_csat"] == {"detail": "없음", "has_minimum": "X"}
    assert practical["practical_full_score"] == "300"
    assert practical["events"] == [
        {"name": "Z-런", "points": "100"},
        {"name": "제자리멀리뛰기", "points": "100"},
        {"name": "윗몸일으키기", "points": "100"},
    ]


def test_gnu_sports_healthcare_record700_practical300():
    result = calculate(_row(37), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 700.35
    assert result.record_full_score == 700.0
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 1000.35


def test_gnu_math_is_not_reflected_and_missing_credits_fill_grade9():
    rows = [Subject(1, 1, "수학", "수학", 30, 1, None, "일반"), Subject(1, 1, "국어", "국어", 10, 1, None, "일반")]
    result = calculate(_row(36), rows, {})
    assert result.status == "ready"
    assert result.record_score == 698.18
    assert any(item.get("source") == "official_min_66_missing_grade9" for item in result.selected_subjects)


def test_gnu_school_violence_total_deduction():
    result = calculate(_row(37), _subjects(), {"school_violence_measure": 4})
    assert result.status == "ready"
    assert result.full_practical_total == 970.35


def test_gnu_practical_absent_is_ineligible():
    result = calculate(_row(36), _subjects(), {"practical_absent": True})
    assert result.status == "gnu_practical_absent_ineligible"
    assert result.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_gnu_physical_education_record800_practical200,
        test_gnu_official_source_hashes_are_locked,
        test_gnu_db_rows_are_locked_to_official_source_hashes,
        test_gnu_current_db_matches_official_department_quota_and_practical_events,
        test_gnu_sports_healthcare_record700_practical300,
        test_gnu_math_is_not_reflected_and_missing_credits_fill_grade9,
        test_gnu_school_violence_total_deduction,
        test_gnu_practical_absent_is_ineligible,
    ]:
        test()
    print("gnu_formula_tests_ok")
