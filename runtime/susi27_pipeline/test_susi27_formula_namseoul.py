from dataclasses import dataclass
import hashlib
import json
import sqlite3
from pathlib import Path

from susi27_university_formula_plugins import calculate


CANONICAL_PDF = "source_files/pdfs_official/남서울대학교/2027_남서울대학교_수시모집요강.pdf"
CANONICAL_TEXT = (
    "/Users/etlab/.miho/discord/guilds/1507988396235296778/channels/"
    "10___1508422955460198420/threads/thread__1513557600497565696/work/"
    "susi27_pipeline/texts/pdfs_official__남서울대학교__2027_남서울대학교_수시모집요강.txt"
)
OFFICIAL_PDF_SHA256 = "248e1ac5afddfd9c02d1936afa434d912c14f0dbfdb9e51243377cdb9315f175"
OFFICIAL_TEXT_SHA256 = "b9e44e10c1bdb95efdf8a8a7924872b7ece86ced27090ebc9b08e8ea6d2e4b62"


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
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.eligibility_json, c.admission_meta_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    regular = [
        Subject(1, 1, "국어", "국어1"),
        Subject(1, 2, "영어", "영어1"),
        Subject(2, 1, "수학", "수학1"),
        Subject(2, 2, "사회", "사회1"),
        Subject(3, 1, "과학", "과학1"),
        Subject(1, 1, "한국사", "한국사1"),
        Subject(1, 2, "국어", "국어2"),
        Subject(2, 1, "영어", "영어2"),
        Subject(2, 2, "수학", "수학2"),
        Subject(3, 1, "사회", "사회2"),
        Subject(3, 1, "과학", "과학2"),
        Subject(2, 2, "한국사", "한국사2"),
    ]
    career = [
        Subject(2, 1, "국어", "진로A1", 1, None, "A"),
        Subject(2, 2, "영어", "진로A2", 1, None, "A"),
        Subject(3, 1, "수학", "진로A3", 1, None, "A"),
    ]
    return regular + career


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_namseoul_canonical_source_pdf_matches_official_refetch():
    assert _sha256("verify_27_audit/fetched_pdfs/남서울대학교.pdf") == OFFICIAL_PDF_SHA256
    assert _sha256(CANONICAL_PDF) == OFFICIAL_PDF_SHA256
    assert _sha256("verify_27_audit/fetched_pdfs/남서울대학교.txt") == OFFICIAL_TEXT_SHA256
    assert _sha256(CANONICAL_TEXT) == OFFICIAL_TEXT_SHA256
    for uid in [109, 111, 112, 113, 114, 116]:
        row = _row(uid)
        assert row["pdf_rel_path"] == CANONICAL_PDF
        assert row["text_path"] == CANONICAL_TEXT


def test_namseoul_practical_track_uses_course30_practical70():
    result = calculate(_row(109), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "NAMSEOUL_2027_TOP12_REGULAR_TOP3_CAREER"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_namseoul_practical_event_scores_use_best_two_average_times_7():
    result = calculate(_row(112), _perfect_subjects(), {"practical_event_scores": [100, 95, 80]})
    assert result.record_score == 300.0
    assert result.full_practical_total == 982.5


def test_namseoul_missing_subjects_are_filled_with_zero_points():
    result = calculate(_row(109), [Subject(1, 1, "국어", "국어1")], {"practical_score": 700})
    assert result.record_score == 20.0
    filler_count = sum(1 for item in result.selected_subjects if item.get("source") == "미이수 과목 최저점 처리")
    assert filler_count == 14


def test_namseoul_school_violence_measure_6_deducts_30_points():
    result = calculate(_row(111), _perfect_subjects(), {"school_violence_measure": 6})
    assert result.full_practical_total == 970.0


def test_namseoul_school_violence_measure_8_is_ineligible():
    result = calculate(_row(111), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.status == "namseoul_school_violence_ineligible"
    assert result.full_practical_total is None


def test_namseoul_comprehensive_interview_is_non_calculation():
    result = calculate(_row(113), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "NAMSEOUL_2027_NON_CALCULATION_TRACK"


def test_namseoul_current_db_matches_official_practical_and_regional_metadata():
    expected = {
        109: ("스포츠건강관리학과", "실기일반", "41", "O"),
        111: ("스포츠건강관리학과", "지역인재", "4", "X"),
        112: ("스포츠비즈니스학과", "실기일반", "40", "O"),
        114: ("스포츠비즈니스학과", "지역인재", "5", "X"),
    }
    events = [{"name": "20m 왕복달리기"}, {"name": "제자리멀리뛰기"}, {"name": "메디신볼 던지기"}]
    for uid, (department, track, quota, ged) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        logic = _json(row, "score_logic_json")
        practical = _json(row, "practical_events_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")["normalized"]
        assert row["department"] == department
        assert row["admission_track"] == track
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert admission_meta["quota"] == quota
        assert raw["1학년비율"] == "학년구분없음"
        assert raw["2학년비율"] == "학년구분없음"
        assert raw["3학년비율"] == "학년구분없음"
        assert raw["검정고시"] == ged
        assert eligibility["검정고시"] is (ged == "O")
        assert logic["semester_weights"]["regular_top_n"] == "12"
        assert logic["semester_weights"]["career_top_n"] == "3"
        assert "학년 학기별 구분 없이" in logic["semester_weights"]["selection_rule"]
        assert practical["selection_rule"] == "3개 종목 중 성적이 높은 2개 종목만 반영"
        assert practical["events"] == events
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False


def test_namseoul_non_calculation_sidecar_is_not_numeric_total():
    for uid in [113, 116]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        logic = _json(row, "score_logic_json")
        sidecar = _json(row, "calculation_test_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")["normalized"]
        assert row["quota"] == "3"
        assert raw["정원"] == "3"
        assert admission_meta["quota"] == "3"
        assert raw["검정고시"] == "X"
        assert eligibility["검정고시"] is False
        assert logic["calculation_scope"] == "non_calculation_track"
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert all(value == "" for value in logic["grade_points"].values())
        assert sidecar["plugin_formula_key"] == "NAMSEOUL_2027_NON_CALCULATION_TRACK"
        assert sidecar["sample_output"]["expected_total_score"] == "not_applicable"
        assert sidecar["sample_output"]["record_score"] == "not_applicable"


if __name__ == "__main__":
    for test in [
        test_namseoul_canonical_source_pdf_matches_official_refetch,
        test_namseoul_practical_track_uses_course30_practical70,
        test_namseoul_practical_event_scores_use_best_two_average_times_7,
        test_namseoul_missing_subjects_are_filled_with_zero_points,
        test_namseoul_school_violence_measure_6_deducts_30_points,
        test_namseoul_school_violence_measure_8_is_ineligible,
        test_namseoul_comprehensive_interview_is_non_calculation,
        test_namseoul_current_db_matches_official_practical_and_regional_metadata,
        test_namseoul_non_calculation_sidecar_is_not_numeric_total,
    ]:
        test()
    print("namseoul_formula_tests_ok")
