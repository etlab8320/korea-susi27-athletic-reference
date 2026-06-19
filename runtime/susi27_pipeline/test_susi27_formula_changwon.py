from dataclasses import dataclass
import hashlib
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "50cce29e517aef565019f43e9d788f42cf82e416890d201c28ead39d774197c5"
OFFICIAL_EVENTS = [
    "수영",
    "배드민턴",
    "테니스",
    "축구",
    "보디빌딩",
    "배구",
    "농구(골밑슛)",
    "100M 달리기/제자리멀리뛰기",
]
OFFICIAL_CATEGORY_QUOTAS = {
    "수영": 2,
    "배드민턴": 2,
    "테니스": 2,
    "축구": 2,
    "보디빌딩": 2,
    "배구": 1,
    "농구(골밑슛)": 1,
    "100M 달리기/제자리멀리뛰기": 14,
}


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = None


def _row():
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id='337'
    """
    return dict(con.execute(query).fetchone())


def _subjects(grade=1, achievement="A"):
    regular = [
        Subject(1, 1, "국어", "국어1", rank_grade=grade),
        Subject(1, 2, "수학", "수학1", rank_grade=grade),
        Subject(1, 1, "영어", "영어1", rank_grade=grade),
        Subject(1, 2, "사회", "사회1", rank_grade=grade),
        Subject(1, 2, "과학", "과학1", rank_grade=grade),
        Subject(2, 1, "국어", "국어2", rank_grade=grade),
        Subject(2, 2, "영어", "영어2", rank_grade=grade),
        Subject(3, 1, "사회", "사회2", rank_grade=grade),
        Subject(2, 1, "과학", "과학미반영", rank_grade=9),
    ]
    career = [
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement=achievement),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement=achievement),
        Subject(3, 1, "수학", "진로수학", rank_grade=None, achievement=achievement),
    ]
    return regular + career


def test_changwon_full_score():
    result = calculate(_row(), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "CHANGWON_2027_ATHLETICS_RECORD300_PRACTICAL700"
    assert any("수능최저 없음" in item for item in result.evidence)


def test_changwon_official_source_and_quota_contract():
    row = _row()
    with open("source_files/pdfs_official/창원대학교/2027_창원대학교_수시모집요강.pdf", "rb") as pdf_file:
        assert hashlib.sha256(pdf_file.read()).hexdigest() == OFFICIAL_PDF_SHA256
    raw = json.loads(row["raw_json"])
    score_logic = json.loads(row["score_logic_json"])
    practical = json.loads(row["practical_events_json"])
    admission_meta = json.loads(row["admission_meta_json"])
    assert row["quota"] == "26"
    assert raw["정원"] == "26"
    assert admission_meta["quota"] == "26"
    assert score_logic["row_quota"] == 26
    assert practical["events"] == OFFICIAL_EVENTS
    assert practical["category_quotas"] == OFFICIAL_CATEGORY_QUOTAS
    assert sum(practical["category_quotas"].values()) == 26
    assert practical["category_quotas"]["100M 달리기/제자리멀리뛰기"] == 14


def test_changwon_grade_and_career_conversion():
    result = calculate(_row(), _subjects(grade=3, achievement="B"), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 3.273
    assert result.record_score == 293.182
    assert result.full_practical_total == 993.182


def test_changwon_career_subjects_use_official_top_three_rule():
    subjects = [
        Subject(1, 1, "국어", "국어1", 3, 1),
        Subject(1, 1, "영어", "영어1", 3, 1),
        Subject(1, 2, "수학", "수학1", 3, 1),
        Subject(1, 2, "사회", "통합사회", 3, 1),
        Subject(1, 2, "과학", "통합과학", 3, 1),
        Subject(2, 1, "국어", "진로A소단위", 1, None, "A"),
        Subject(2, 1, "영어", "진로A대단위", 4, None, "A"),
        Subject(2, 1, "사회", "진로B소단위", 1, None, "B"),
        Subject(2, 1, "수학", "진로B대단위제외", 5, None, "B"),
    ]

    result = calculate(_row(), subjects, {})

    assert result.status == "ready"
    assert result.record_score == 299.571
    assert len(result.selected_subjects) == 8


def test_changwon_second_grade_science_is_not_reflected_for_arts_sports():
    result = calculate(_row(), _subjects(), {})
    used = [item["subject"] for item in result.selected_subjects if item.get("converted_grade")]
    assert "과학1" in used
    assert "과학미반영" not in used


def test_changwon_korean_history_is_not_reflected():
    subjects = _subjects()
    subjects.append(Subject(1, 1, "한국사", "한국사", credit=3, rank_grade=9))
    result = calculate(_row(), subjects, {})
    used = [item["subject"] for item in result.selected_subjects if item.get("converted_grade")]
    assert "한국사" not in used
    assert result.record_score == 300.0


def test_changwon_practical_score_passthrough_and_cap():
    result = calculate(_row(), _subjects(), {"practical_event_scores": [200, 240, 260]})
    capped = calculate(_row(), _subjects(), {"practical_score": 999})
    assert result.status == "ready"
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0
    assert capped.practical_full_score == 700.0


def test_changwon_practical_absent_is_ineligible():
    result = calculate(_row(), _subjects(), {"practical_event_absent": True})
    assert result.status == "changwon_practical_absent_ineligible"
    assert result.full_practical_total is None


def test_changwon_school_violence_uses_highest_measure():
    result = calculate(_row(), _subjects(), {"school_violence_measures": [4, 8]})
    assert result.status == "ready"
    assert result.full_practical_total == 900.0


if __name__ == "__main__":
    for test in [
        test_changwon_full_score,
        test_changwon_official_source_and_quota_contract,
        test_changwon_grade_and_career_conversion,
        test_changwon_career_subjects_use_official_top_three_rule,
        test_changwon_second_grade_science_is_not_reflected_for_arts_sports,
        test_changwon_korean_history_is_not_reflected,
        test_changwon_practical_score_passthrough_and_cap,
        test_changwon_practical_absent_is_ineligible,
        test_changwon_school_violence_uses_highest_measure,
    ]:
        test()
    print("changwon_formula_tests_ok")
