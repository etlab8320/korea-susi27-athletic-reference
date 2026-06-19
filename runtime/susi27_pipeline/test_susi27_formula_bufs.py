from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.admission_meta_json, c.eligibility_json,
               c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    return [
        Subject(1, 1, "국어", "국어1"),
        Subject(1, 2, "영어", "영어1"),
        Subject(2, 1, "수학", "수학1"),
        Subject(2, 2, "국어", "국어2"),
        Subject(3, 1, "영어", "영어2"),
        Subject(1, 1, "사회", "사회1"),
        Subject(1, 2, "한국사", "한국사1"),
        Subject(2, 1, "과학", "과학1"),
        Subject(2, 2, "제2외국어", "일본어1"),
        Subject(3, 1, "사회", "사회2"),
        Subject(3, 2, "국어", "반영제외"),
    ]


def test_bufs_practical_track_uses_course40_practical60_without_attendance():
    result = calculate(_row(206), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0


def test_bufs_interview_track_uses_course70_interview30():
    result = calculate(_row(213), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 700.0
    assert result.record_full_score == 700.0
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 1000.0
    assert any("면접" in warning for warning in result.warnings)


def test_bufs_missing_subjects_are_filled_as_grade_9():
    result = calculate(_row(206), [Subject(1, 1, "국어", "국어1")], {"practical_score": 600})
    assert result.status == "ready"
    assert result.record_score == 292.0
    filler_count = sum(
        1
        for item in result.selected_subjects
        if item.get("source") == "official_missing_subject_filled_as_grade_9"
    )
    assert filler_count == 9


def test_bufs_school_violence_measure_8_deducts_40_points():
    result = calculate(_row(213), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.full_practical_total == 960.0


def test_bufs_school_violence_measure_9_deducts_80_points():
    result = calculate(_row(213), _perfect_subjects(), {"school_violence_measure": 9})
    assert result.full_practical_total == 920.0


def test_bufs_student_document_is_non_calculation_track():
    result = calculate(_row(215), _perfect_subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "BUFS_2027_STUDENT_DOCUMENT_NON_CALCULATION"


def test_bufs_db_formula_key_and_minimum_csat_are_normalized():
    expected_keys = {
        206: "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL",
        209: "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL",
        213: "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL",
        215: "BUFS_2027_STUDENT_DOCUMENT_NON_CALCULATION",
        216: "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL",
        218: "BUFS_2027_STUDENT_DOCUMENT_NON_CALCULATION",
    }
    for uid, formula_key in expected_keys.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission_meta = json.loads(row["admission_meta_json"])
        eligibility = json.loads(row["eligibility_json"])
        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_bufs_practical_events_match_official_guide():
    expected = ["100m 구간달리기", "제자리 멀리뛰기", "Z자 달리기", "메디신볼 던지기"]
    for uid in (206, 209):
        row = _row(uid)
        events = json.loads(row["practical_events_json"])
        assert [item["name"] for item in events["events"]] == expected
        assert events["practical_full_score"] == "600"
        assert "4개 종목 중 3개" in events["selection_rule"]


if __name__ == "__main__":
    for test in [
        test_bufs_practical_track_uses_course40_practical60_without_attendance,
        test_bufs_interview_track_uses_course70_interview30,
        test_bufs_missing_subjects_are_filled_as_grade_9,
        test_bufs_school_violence_measure_8_deducts_40_points,
        test_bufs_school_violence_measure_9_deducts_80_points,
        test_bufs_student_document_is_non_calculation_track,
    ]:
        test()
    print("bufs_formula_tests_ok")
