from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


EXPECTED_TEXT_SHA256 = "a05aa7dc647f1b98e53675e5acd15dbeff32c6e162ad30707620057334b1dc5b"
EXPECTED_PDF_SHA256 = "38bafe4dba90b6106d3102e2a178803d7fa4630b8c766e1098fa2d33e7206cb7"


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


def _regular_subjects(rank_grade=1):
    groups = ["국어", "수학", "영어", "한국사", "사회", "과학"]
    return [
        Subject(1 + index // 8, 1 if index % 2 == 0 else 2, groups[index % len(groups)], f"일반{index}", 1, rank_grade)
        for index in range(12)
    ]


def _career_subjects(achievement="A"):
    return [
        Subject(1, 1, "기타", f"진로{index}", 1, None, achievement)
        for index in range(4)
    ]


def _json(value):
    return json.loads(value)


def test_silla_official_sources_are_locked():
    text = Path("verify_27_audit/fetched_pdfs/신라대학교.txt")
    active = Path("texts/pdfs_official__신라대학교__2027_신라대학교_수시모집요강.txt")
    pdf = Path("verify_27_audit/fetched_pdfs/신라대학교.pdf")
    active_pdf = Path("source_files/pdfs_official/신라대학교/2027_신라대학교_수시모집요강.pdf")
    assert hashlib.sha256(text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256
    assert hashlib.sha256(active.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256


def test_silla_practical_excellence_is_record250_practical750():
    result = calculate(_row(265), _regular_subjects(1), {})
    assert result.status == "ready"
    assert result.formula_key == "SILLA_2027_PRACTICAL_RECORD250_PRACTICAL750"
    assert result.record_score == 250.0
    assert result.record_full_score == 250.0
    assert result.practical_full_score == 750.0
    assert result.full_practical_total == 1000.0


def test_silla_practical_raw_100_point_events_scale_to_250_each():
    result = calculate(_row(265), _regular_subjects(1), {"practical_event_scores": [100, 96, 96, 0]})

    assert result.status == "ready"
    assert result.record_score == 250.0
    assert result.practical_full_score == 730.0
    assert result.full_practical_total == 980.0


def test_silla_practical_scaled_250_point_events_still_pass_through():
    result = calculate(_row(265), _regular_subjects(1), {"practical_event_scores": [250, 240, 240, 0]})

    assert result.status == "ready"
    assert result.practical_full_score == 730.0
    assert result.full_practical_total == 980.0


def test_silla_practical_metadata_matches_official_four_events_three_reflected():
    row = _row(265)
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    meta = _json(row["admission_meta_json"])
    practical = _json(row["practical_events_json"])
    assert raw["수능최저"] == "없음"
    assert raw["최저기준"] == "없음"
    assert score_logic["formula_key"] == "SILLA_2027_PRACTICAL_RECORD250_PRACTICAL750"
    assert score_logic["max_career_subjects"] == 3
    assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert meta["quota"] == "23"
    assert meta["stage2"]["student_record"] == "11.8"
    assert meta["stage2"]["practical"] == "88.2"
    assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
    assert practical["practical_full_score"] == "750"
    assert practical["practical_weight_percent"] == "88.2"
    assert practical["first_deduction"] == "10"
    assert raw["실기1감점수"] == "10"
    assert practical["reflected_event_count"] == 3
    assert [event["name"] for event in practical["events"]] == ["Z달리기", "제자리멀리뛰기", "좌전굴", "메디신볼 던지기"]
    assert all(event["full_score"] == 250 for event in practical["events"])
    assert practical["official_score_table_first_gap"] == "100점→96점: 원점수 4점, 종목별 250점 환산 첫 감점 10점"


def test_silla_interview_uses_only_four_career_subjects_by_default():
    transcript = _regular_subjects(1) + _career_subjects("B")
    result = calculate(_row(273), transcript, {})
    assert result.status == "ready"
    assert result.formula_key == "SILLA_2027_INTERVIEW_RECORD600_INTERVIEW400"
    assert result.reflected_average_grade == 3.0
    assert result.record_score == 540.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 940.0


def test_silla_interview_metadata_matches_official_quota_and_formula_key():
    row = _row(273)
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    meta = _json(row["admission_meta_json"])

    assert row["quota"] == "6"
    assert raw["정원"] == "6"
    assert meta["quota"] == "6"
    assert score_logic["formula_key"] == "SILLA_2027_INTERVIEW_RECORD600_INTERVIEW400"


def test_silla_record100_track_uses_1000_point_table():
    result = calculate(_row(278), _regular_subjects(2), {})
    assert result.status == "ready"
    assert result.formula_key == "SILLA_2027_RECORD1000"
    assert result.record_score == 980.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 980.0


def test_silla_record100_target_rows_expose_formula_key_and_no_minimum_csat():
    for uid in (271, 278, 279):
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert raw["수능최저"] == "없음"
        assert raw["최저기준"] == "없음"
        assert score_logic["formula_key"] == "SILLA_2027_RECORD1000"
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_silla_school_violence_deducts_highest_measure_from_total_score():
    result = calculate(_row(265), _regular_subjects(1), {"school_violence_measures": [1, 4, 8]})

    assert result.status == "ready"
    assert result.record_score == 250.0
    assert result.full_practical_total == 950.0
    assert result.selected_subjects[-1]["subject"] == "학교폭력 감점"
    assert result.selected_subjects[-1]["point"] == -50.0


def test_silla_eligibility_normalized_flags_follow_official_restrictions():
    rural = _json(_row(271)["eligibility_json"])
    general = _json(_row(278)["eligibility_json"])
    specialized = _json(_row(279)["eligibility_json"])

    assert rural["qualification_exam"] == "X"
    assert rural["sports_high_school"] == "X"
    assert rural["normalized"]["검정고시"] is False
    assert rural["normalized"]["체육고"] is False

    assert general["sports_high_school"] == "X"
    assert general["specialized_vocational_high_school"] == "X"
    assert general["normalized"]["체육고"] is False
    assert general["normalized"]["특성화고"] is False

    assert specialized["qualification_exam"] == "X"
    assert specialized["general_high_school"] == "X"
    assert specialized["normalized"]["검정고시"] is False
    assert specialized["normalized"]["일반고"] is False
    assert specialized["normalized"]["체육고"] is True


def test_silla_calculation_test_sidecars_are_refreshed_to_official_totals():
    practical_calc = _json(_row(265)["calculation_test_json"])
    interview_calc = _json(_row(273)["calculation_test_json"])
    assert practical_calc["plugin_formula_key"] == "SILLA_2027_PRACTICAL_RECORD250_PRACTICAL750"
    assert practical_calc["sample_output"]["expected_total_score"] == "1000"
    assert interview_calc["plugin_formula_key"] == "SILLA_2027_INTERVIEW_RECORD600_INTERVIEW400"
    assert interview_calc["sample_output"]["expected_total_score"] == "1000"


if __name__ == "__main__":
    for test in [
        test_silla_official_sources_are_locked,
        test_silla_practical_excellence_is_record250_practical750,
        test_silla_practical_raw_100_point_events_scale_to_250_each,
        test_silla_practical_scaled_250_point_events_still_pass_through,
        test_silla_practical_metadata_matches_official_four_events_three_reflected,
        test_silla_interview_uses_only_four_career_subjects_by_default,
        test_silla_record100_track_uses_1000_point_table,
        test_silla_record100_target_rows_expose_formula_key_and_no_minimum_csat,
        test_silla_school_violence_deducts_highest_measure_from_total_score,
        test_silla_eligibility_normalized_flags_follow_official_restrictions,
        test_silla_calculation_test_sidecars_are_refreshed_to_official_totals,
    ]:
        test()
    print("silla_formula_tests_ok")
