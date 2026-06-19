from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/우석대학교/2027_우석대학교_수시모집요강.pdf")
OFFICIAL_PDF_SHA256 = "f6057c0a7a2a35270fba92aa59c9ed8f93250e2bd39daccfd172eb63505c85c9"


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
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, q.status q_status, q.reason q_reason,
                   c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.calculation_test_json,
                   c.admission_meta_json, c.eligibility_json,
                   c.normalization_status_json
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


def _subjects():
    groups = ["국어", "수학", "영어", "사회", "과학", "한국사", "국어", "수학", "영어", "사회"]
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 1), (1, 1), (1, 2), (2, 1), (2, 2)]
    rows = [Subject(grade, semester, group, f"{group}{i}", 2, 1) for i, (group, (grade, semester)) in enumerate(zip(groups, terms))]
    rows.append(Subject(2, 1, "국어", "진로국어", 1, None, "A"))
    return rows


def test_woosuk_official_pdf_hash_is_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256


def test_woosuk_current_db_matches_official_quota_track_and_rural_exclusions():
    for uid, quota in [(285, "19"), (289, "25"), (296, "24")]:
        practical = _row(uid)
        practical_raw = _json(practical, "raw_json")
        assert practical["admission_track"] == "실기일반"
        assert practical["quota"] == quota
        assert practical_raw["정원"] == quota

    course = _row(297)
    course_raw = _json(course, "raw_json")
    assert course["admission_track"] == "학생부교과(교과)"
    assert course_raw["전형명"] == "학생부교과(교과)"

    for uid in [287, 295, 300]:
        row = _row(uid)
        raw = _json(row, "raw_json")
        eligibility = _json(row, "eligibility_json")
        normalized = eligibility["normalized"]
        assert raw["체육고"] == "X"
        assert eligibility["qualification_exam"] == "X"
        assert eligibility["sports_high_school"] == "X"
        assert eligibility["special_purpose_high_school"] == "X"
        assert normalized["체육고"] is False
        assert normalized["특목고"] is False


def test_woosuk_practical_events_match_official_common_practical_table():
    expected = {
        285: ["왕복달리기(10M)", "제자리멀리뛰기", "윗몸일으키기"],
        286: ["왕복달리기(10M)", "제자리높이뛰기", "메디신볼던지기"],
        287: ["왕복달리기(10M)", "제자리높이뛰기", "메디신볼던지기"],
        289: ["왕복달리기(10M)", "제자리높이뛰기", "메디신볼던지기"],
        293: ["왕복달리기(10M)", "제자리멀리뛰기", "메디신볼던지기"],
        295: ["왕복달리기(10M)", "제자리멀리뛰기", "메디신볼던지기"],
        296: ["왕복달리기(10M)", "제자리멀리뛰기", "메디신볼던지기"],
    }
    for uid, names in expected.items():
        row = _row(uid)
        practical = _json(row, "practical_events_json")
        assert [event["name"] for event in practical["events"]] == names
        assert practical["event_count"] == 3
        assert practical["reflected_event_count"] == 3
        assert practical["practical_full_score"] == "240"


def test_woosuk_practical_and_course_formula_smoke():
    practical = calculate(_row(285), _subjects(), {})
    assert practical.status == "ready"
    assert practical.record_score == 40.0
    assert practical.record_full_score == 40.0
    assert practical.practical_full_score == 360.0
    assert practical.full_practical_total == 400.0
    assert practical.formula_key == "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120"

    course = calculate(_row(297), _subjects(), {})
    assert course.status == "ready"
    assert course.admission_track == "학생부교과(교과)"
    assert course.record_score == 410.0
    assert course.record_full_score == 410.0
    assert course.full_practical_total == 410.0
    assert course.formula_key == "WOOSUK_2027_COURSE_TOP10_CREDIT_WEIGHTED_RECORD400_PLUS_CAREER10"


def test_woosuk_all_target_rows_have_official_formula_key_and_no_csat_minimum():
    expected = {
        285: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        286: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        287: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        289: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        293: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        295: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        296: "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
        297: "WOOSUK_2027_COURSE_TOP10_CREDIT_WEIGHTED_RECORD400_PLUS_CAREER10",
        299: "WOOSUK_2027_COURSE_TOP10_CREDIT_WEIGHTED_RECORD400_PLUS_CAREER10",
        300: "WOOSUK_2027_COURSE_TOP10_CREDIT_WEIGHTED_RECORD400_PLUS_CAREER10",
    }
    for uid, formula_key in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")
        result = calculate(row, _subjects(), {})

        assert result.status == "ready"
        assert result.formula_key == formula_key
        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["formula_key"] == formula_key
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["subject_flags"] == {
            "국어": "O",
            "수학": "O",
            "영어": "O",
            "사회": "O",
            "과학": "O",
            "한국사": "O",
            "기타": "X",
        }


def test_woosuk_school_violence_uses_highest_measure_only_and_9_is_ineligible():
    result = calculate(_row(285), _subjects(), {"school_violence_measures": [1, 4, 8]})

    assert result.status == "ready"
    assert result.full_practical_total == pytest.approx(370.0)

    ineligible = calculate(_row(285), _subjects(), {"school_violence_measure": 9})

    assert ineligible.status == "school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_woosuk_practical_events_and_absence_contract():
    result = calculate(_row(285), _subjects(), {"practical_event_scores": [70, 70, 70], "interview_score": 100})

    assert result.status == "ready"
    assert result.practical_full_score == pytest.approx(310.0)
    assert result.full_practical_total == pytest.approx(350.0)

    absent = calculate(_row(285), _subjects(), {"practical_absent": True})

    assert absent.status == "practical_absent_ineligible"
    assert absent.full_practical_total is None


if __name__ == "__main__":
    for test in [
        test_woosuk_official_pdf_hash_is_locked,
        test_woosuk_current_db_matches_official_quota_track_and_rural_exclusions,
        test_woosuk_practical_events_match_official_common_practical_table,
        test_woosuk_practical_and_course_formula_smoke,
    ]:
        test()
    print("woosuk_formula_tests_ok")
