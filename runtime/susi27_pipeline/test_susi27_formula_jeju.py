from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/제주대학교/2027_제주대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__제주대학교__2027_제주대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "ed4f8103a7b2dd2e27e53a1f78743b3e10f8023fc2b6c8fd15ddd041d922b9d3"
OFFICIAL_TEXT_SHA256 = "cb200255647c41b3b198a66daf55ef152ec4113c5bf7eadbc7566623db570e49"
SOURCE_ROWS = [324, 325, 326]


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    course_type: str = "일반선택"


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


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _current_subjects(rank_grade=1, achievement="A"):
    rows = [
        Subject(1, 1, "국어", "국어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "수학", "수학", 4, rank_grade, None, "공통"),
        Subject(1, 1, "영어", "영어", 4, rank_grade, None, "공통"),
        Subject(1, 1, "사회", "통합사회", 3, rank_grade, None, "공통"),
        Subject(1, 1, "과학", "통합과학", 3, rank_grade, None, "공통"),
        Subject(2, 1, "국어", "문학", 4, rank_grade, None, "일반"),
        Subject(2, 1, "영어", "영어I", 4, rank_grade, None, "일반"),
        Subject(2, 1, "사회", "생활과윤리", 3, rank_grade, None, "일반"),
    ]
    rows.extend([
        Subject(3, 1, "국어", "심화국어", 2, None, achievement, "진로"),
        Subject(3, 1, "영어", "진로영어", 2, None, achievement, "진로"),
        Subject(3, 1, "과학", "생활과과학", 2, None, achievement, "진로"),
    ])
    return rows


def test_jeju_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_jeju_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        school_info = _json(row, "school_info_json")
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_jeju_sports_science_regional_uses_record900_practical100():
    result = calculate(_row(324), _current_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "JEJU_2027_OFFICIAL_COURSE_GROUPS_PRACTICAL"
    assert result.record_score == 900.0
    assert result.record_full_score == 900.0
    assert result.practical_full_score == 100.0
    assert result.full_practical_total == 1000.0


def test_jeju_current_metadata_matches_official_semester_and_subject_scope():
    minimum_details = {
        324: "국어, 수학, 영어, 탐구(2과목 평균, 소수점 이하 절사) 중 2개 영역 등급 합 10 이내, 한국사 필수 응시",
        326: "국어, 수학, 영어, 탐구(2과목 평균, 소수점 이하 절사) 중 2개 영역 등급 합 8 이내, 한국사 필수 응시",
    }
    for uid in [324, 326]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")
        assert raw["N학년비율"] == "3-1"
        assert score_logic["semester_weights"]["N학년"] == "3-1"
        assert score_logic["semester_scope"]["2027_2_expected"] == "3학년 1학기까지"
        assert raw["과학반영"] == "O"
        assert score_logic["subject_flags"]["과학"] == "O"
        assert score_logic["subject_flags"]["한국사"] == "X"
        assert score_logic["minimum_csat"] == {"has_minimum": True, "detail": minimum_details[uid]}
        assert admission["minimum_csat"] == {"has_minimum": True, "detail": minimum_details[uid]}
        assert eligibility["minimum_csat"] == {"has_minimum": True, "detail": minimum_details[uid]}


def test_jeju_current_formula_excludes_korean_history_from_regular_subjects():
    rows = _current_subjects(rank_grade=9, achievement="C")
    rows.append(Subject(2, 1, "한국사", "한국사", 20, 1, None, "일반"))
    result = calculate(_row(324), rows, {})
    assert result.record_score == 756.0


def test_jeju_current_practical_events_match_official_rows():
    sports = _json(_row(324), "practical_events_json")
    assert [event["name"] for event in sports["events"]] == [
        "턱걸이(남)/오래매달리기(여)",
        "윗몸앞으로굽히기",
        "제자리높이뛰기",
    ]
    assert sports["practical_full_score"] == "100"

    regional = _json(_row(326), "practical_events_json")
    assert [event["name"] for event in regional["events"]] == [
        "20m왕복달리기(20m*4회)",
        "서서 윗몸 앞으로 굽히기",
        "농구",
    ]
    assert regional["practical_full_score"] == "150"
    assert regional["no_practical"] is False


def test_jeju_physical_education_general_is_not_in_official_guide():
    row = _row(325)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    practical = _json(row, "practical_events_json")
    result = calculate(row, _current_subjects(rank_grade=2, achievement="B"), {})

    assert row["source_status"] == "not_in_2027_official_guide"
    assert row["q_status"] == "non_calculation_track"
    assert row["quota"] == "0"
    assert raw["정원"] == "0"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
    assert score_logic["calculation_scope"] == "not_in_2027_official_guide"
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "공식 2027 수시모집요강 모집 없음"}
    assert score_logic["grade_points"] == {}
    assert practical["practical_applicability"] == "not_in_2027_official_guide"
    assert result.status == "non_calculation_track"
    assert result.formula_key == "JEJU_2027_NOT_IN_OFFICIAL_GUIDE"
    assert result.full_practical_total is None


def test_jeju_missing_general_uses_common_and_career_weights():
    rows = [row for row in _current_subjects(rank_grade=1, achievement="B") if row.course_type != "일반"]
    result = calculate(_row(326), rows, {})
    assert result.status == "ready"
    assert result.record_score == 842.35


def test_jeju_sports_science_applies_official_practical_multipliers():
    result = calculate(_row(324), _current_subjects(), {
        "practical_event_scores": {"턱걸이": 20, "윗몸앞으로굽히기": 20, "제자리높이뛰기": 20}
    })
    assert result.status == "ready"
    assert result.full_practical_total == 1000.0


def test_jeju_physical_education_practical_events_do_not_use_sports_science_multipliers():
    result = calculate(_row(326), _current_subjects(), {
        "practical_event_scores": {
            "20m왕복달리기": 40,
            "서서 윗몸 앞으로 굽히기": 40,
            "농구": 40,
        }
    })

    assert result.status == "ready"
    assert result.practical_full_score == 120.0
    assert result.full_practical_total == 970.0


def test_jeju_school_violence_deduction_and_ineligible():
    deducted = calculate(_row(326), _current_subjects(), {"school_violence_measure": 4})
    assert deducted.status == "ready"
    assert deducted.full_practical_total == 950.0
    ineligible = calculate(_row(326), _current_subjects(), {"school_violence_measure": 8})
    assert ineligible.status == "jeju_school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_jeju_legacy_2021_or_before_uses_year_weights():
    rows = [
        Subject(1, 1, "과학", "과학", 3, 2, None, "일반"),
        Subject(2, 1, "사회", "사회", 3, 2, None, "일반"),
        Subject(3, 1, "국어", "국어", 3, 2, None, "일반"),
    ]
    result = calculate(_row(324), rows, {"legacy_2021_or_before": True})
    assert result.status == "ready"
    assert result.record_score == 882.0


if __name__ == "__main__":
    for test in [
        test_jeju_official_source_hashes_are_locked,
        test_jeju_db_rows_are_locked_to_official_source_hashes,
        test_jeju_sports_science_regional_uses_record900_practical100,
        test_jeju_current_metadata_matches_official_semester_and_subject_scope,
        test_jeju_current_formula_excludes_korean_history_from_regular_subjects,
        test_jeju_current_practical_events_match_official_rows,
        test_jeju_physical_education_general_is_not_in_official_guide,
        test_jeju_missing_general_uses_common_and_career_weights,
        test_jeju_sports_science_applies_official_practical_multipliers,
        test_jeju_physical_education_practical_events_do_not_use_sports_science_multipliers,
        test_jeju_school_violence_deduction_and_ineligible,
        test_jeju_legacy_2021_or_before_uses_year_weights,
    ]:
        test()
    print("jeju_formula_tests_ok")
