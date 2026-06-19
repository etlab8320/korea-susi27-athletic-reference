from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


EXPECTED_TEXT_SHA256 = "332e4be3828416879e39c11d64b172ebc3a896e1eecd62a630552411102df491"
EXPECTED_PDF_SHA256 = "2c646788800a5fd13ee991732eaf4dc1e821e800f4f9ec73a12db2bdd232b664"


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
               c.admission_meta_json,
               c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1):
    return [
        Subject(1, 1, "국어", "국어1", rank_grade=rank_grade),
        Subject(1, 2, "국어", "국어2", rank_grade=rank_grade),
        Subject(2, 1, "수학", "수학1", rank_grade=rank_grade),
        Subject(2, 2, "수학", "수학2", rank_grade=rank_grade),
        Subject(1, 1, "영어", "영어1", rank_grade=rank_grade),
        Subject(2, 1, "영어", "영어2", rank_grade=rank_grade),
        Subject(1, 1, "사회", "사회1", rank_grade=rank_grade),
        Subject(1, 2, "과학", "과학1", rank_grade=rank_grade),
        Subject(2, 1, "한국사", "한국사", rank_grade=rank_grade),
        Subject(3, 1, "기술가정", "정보", rank_grade=rank_grade),
    ]


def _short_subjects(rank_grade=2):
    return _subjects(rank_grade)[:-1]


def _json(value):
    return json.loads(value)


def test_inje_official_sources_are_locked():
    text = Path("verify_27_audit/fetched_pdfs/인제대학교.txt")
    active_text = Path("texts/pdfs_official__인제대학교__2027_인제대학교_수시모집요강.txt")
    pdf = Path("verify_27_audit/fetched_pdfs/인제대학교.pdf")
    active_pdf = Path("source_files/pdfs_official/인제대학교/2027_인제대학교_수시모집요강.pdf")
    assert hashlib.sha256(text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256


def test_inje_practical_track_uses_record30_interview20_practical50():
    result = calculate(_row(310), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "INJE_2027_OFFICIAL_10_SUBJECT_RECORD_COMPONENTS"
    assert result.record_score == 30.0
    assert result.record_full_score == 30.0
    assert result.practical_full_score == 70.0
    assert result.full_practical_total == 100.0


def test_inje_second_grade_practical_track_uses_total_grade_sum_formula():
    result = calculate(_row(310), _subjects(2), {})
    assert result.record_score == 28.05
    assert result.full_practical_total == 98.05


def test_inje_specialized_track_uses_record80_interview20():
    result = calculate(_row(321), _subjects(), {})
    assert result.record_score == 80.0
    assert result.record_full_score == 80.0
    assert result.practical_full_score == 20.0
    assert result.full_practical_total == 100.0


def test_inje_need_based_and_rural_tracks_are_record100():
    need_based = calculate(_row(319), _subjects(), {})
    rural = calculate(_row(320), _subjects(), {})
    assert need_based.record_score == 100.0
    assert need_based.full_practical_total == 100.0
    assert rural.record_score == 100.0
    assert rural.full_practical_total == 100.0


def test_inje_record100_short_subjects_use_average_grade_formula():
    need_based = calculate(_row(319), _short_subjects(2), {})
    rural = calculate(_row(320), _short_subjects(2), {})

    assert need_based.record_score == 93.5
    assert need_based.reflected_average_grade == 2.0
    assert need_based.full_practical_total == 93.5
    assert rural.record_score == 93.5
    assert rural.full_practical_total == 93.5


def test_inje_specialized_short_subjects_use_average_grade_formula():
    result = calculate(_row(321), _short_subjects(2), {})

    assert result.record_score == 74.8
    assert result.reflected_average_grade == 2.0
    assert result.full_practical_total == 94.8


def test_inje_school_violence_measure_8_deducts_seven_percent():
    result = calculate(_row(310), _subjects(), {"school_violence_measure": 8})
    assert result.full_practical_total == 93.0


def test_inje_practical_track_accepts_event_scores_and_interview_score():
    result = calculate(_row(310), _subjects(), {"practical_event_scores": [240, 230], "interview_score": 18})
    assert result.record_score == 30.0
    assert result.practical_full_score == 70.0
    assert result.full_practical_total == 95.0


def test_inje_practical_and_interview_absences_are_ineligible():
    practical_absent = calculate(_row(310), _subjects(), {"practical_event_absent": True})
    practical_interview_absent = calculate(_row(310), _subjects(), {"interview_absent": True})
    specialized_interview_absent = calculate(_row(321), _subjects(), {"interview_absent": True})

    assert practical_absent.status == "practical_absent_ineligible"
    assert practical_absent.full_practical_total is None
    assert practical_interview_absent.status == "interview_absent_ineligible"
    assert specialized_interview_absent.status == "interview_absent_ineligible"


def test_inje_all_target_tracks_have_no_minimum_csat_contract():
    for uid in (310, 319, 320, 321):
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        admission = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_inje_raw_grade_points_and_department_names_match_official_guide():
    common = {"1": "100", "2": "93.5", "3": "87", "4": "80.5", "5": "74", "6": "67.5", "7": "61", "8": "54.5", "9": "48"}
    specialized = {"1": "80", "2": "74.8", "3": "69.6", "4": "64.4", "5": "59.2", "6": "54", "7": "48.8", "8": "43.6", "9": "38.4"}
    practical = {"1": "30", "2": "28.05", "3": "26.1", "4": "24.15", "5": "22.2", "6": "20.25", "7": "18.3", "8": "16.35", "9": "14.4"}

    for uid, expected in [(310, practical), (319, common), (320, common), (321, specialized)]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        assert row["department"] == "스포츠헬스케어학부(스포츠산업ㆍ재활전공)"
        assert raw["학과명"] == "스포츠헬스케어학부(스포츠산업ㆍ재활전공)"
        assert {grade: raw[f"{grade}등급점수"] for grade in expected} == expected
        assert score_logic["grade_points"] == expected
        assert score_logic["subject_flags"]["기타"] == "O"


def test_inje_non_practical_tracks_have_no_practical_metadata():
    for uid in (319, 320, 321):
        practical = _json(_row(uid)["practical_events_json"])
        assert practical["no_practical"] is True
        assert practical["events"] == []
        assert practical["practical_applicability"] == "not_applicable_for_this_admission_track"


def test_inje_rural_and_specialized_eligibility_flags_match_official_guide():
    rural = _json(_row(320)["eligibility_json"])
    specialized = _json(_row(321)["eligibility_json"])
    assert rural["qualification_exam"] == "X"
    assert rural["sports_high_school"] == "X"
    assert rural["normalized"]["검정고시"] is False
    assert rural["normalized"]["체육고"] is False

    assert specialized["qualification_exam"] == "X"
    assert specialized["sports_high_school"] == "O"
    assert specialized["normalized"]["검정고시"] is False
    assert specialized["normalized"]["체육고"] is True


if __name__ == "__main__":
    for test in [
        test_inje_official_sources_are_locked,
        test_inje_practical_track_uses_record30_interview20_practical50,
        test_inje_second_grade_practical_track_uses_total_grade_sum_formula,
        test_inje_specialized_track_uses_record80_interview20,
        test_inje_need_based_and_rural_tracks_are_record100,
        test_inje_record100_short_subjects_use_average_grade_formula,
        test_inje_specialized_short_subjects_use_average_grade_formula,
        test_inje_school_violence_measure_8_deducts_seven_percent,
        test_inje_practical_track_accepts_event_scores_and_interview_score,
        test_inje_practical_and_interview_absences_are_ineligible,
        test_inje_all_target_tracks_have_no_minimum_csat_contract,
        test_inje_raw_grade_points_and_department_names_match_official_guide,
        test_inje_non_practical_tracks_have_no_practical_metadata,
        test_inje_rural_and_specialized_eligibility_flags_match_official_guide,
    ]:
        test()
    print("inje_formula_tests_ok")
