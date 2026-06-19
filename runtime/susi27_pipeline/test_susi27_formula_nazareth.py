from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


EXPECTED_OFFICIAL_PDF_SHA256 = "e90a04b7cf9e1786c345d41d84b952971fa616023e9e5ebc1d20fb05991291bc"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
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
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json_field(row, field):
    return json.loads(row[field])


def _subjects(rank_grade=1):
    rows = []
    for grade in [1, 2, 3]:
        semesters = [1, 2] if grade < 3 else [1]
        for semester in semesters:
            for category in ["국어", "영어", "수학"]:
                rows.append(Subject(grade, semester, category, f"{category}{grade}-{semester}", 3, rank_grade))
    return rows


def test_nazareth_official_source_pdf_is_canonical_2027_susi():
    row = _row(107)
    pdf_path = Path(row["pdf_rel_path"])

    assert row["source_status"] == "official_pdf_codex_verified"
    assert pdf_path.as_posix() == "source_files/pdfs_official/나사렛대학교/2027_나사렛대학교_수시모집요강.pdf"
    assert hashlib.sha256(pdf_path.read_bytes()).hexdigest() == EXPECTED_OFFICIAL_PDF_SHA256


def test_nazareth_rural_rehab_sports_quota_and_eligibility_match_official_guide():
    row = _row(107)
    raw = _json_field(row, "raw_json")
    eligibility = _json_field(row, "eligibility_json")

    assert row["admission_track"] == "농어촌학생"
    assert row["quota"] == "2"
    assert raw["정원"] == "2"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["special_purpose_high_school"] == "X"
    assert eligibility["normalized"]["검정고시"] is False
    assert eligibility["normalized"]["체육고"] is False
    assert eligibility["normalized"]["특목고"] is False


def test_nazareth_general_rehab_sports_quota_matches_official_guide():
    row = _row(108)
    raw = _json_field(row, "raw_json")
    meta = _json_field(row, "admission_meta_json")

    assert row["admission_track"] == "일반학생"
    assert row["quota"] == "65"
    assert raw["정원"] == "65"
    assert meta["quota"] == "65"
    assert raw["검정고시"] == "O"
    assert raw["체육고"] == "O"


def test_nazareth_general_uses_record100_practical900():
    row = _row(108)
    score_logic = _json_field(row, "score_logic_json")
    raw = _json_field(row, "raw_json")
    meta = _json_field(row, "admission_meta_json")
    eligibility = _json_field(row, "eligibility_json")

    assert score_logic["formula_key"] == "NAZARETH_2027_OFFICIAL_REHAB_SPORTS_RECORD100_PRACTICAL900"
    assert raw["minimum_csat"]["has_minimum"] is False
    assert score_logic["minimum_csat"]["has_minimum"] is False
    assert meta["minimum_csat"]["has_minimum"] is False
    assert eligibility["minimum_csat"]["has_minimum"] is False

    result = calculate(_row(108), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "NAZARETH_2027_OFFICIAL_REHAB_SPORTS_RECORD100_PRACTICAL900"
    assert result.record_score == 100.0
    assert result.record_full_score == 100.0
    assert result.practical_full_score == 900.0
    assert result.full_practical_total == 1000.0


def test_nazareth_taekwondo_tracks_match_official_pdf_quota_and_no_record():
    expected = {
        453: ("일반학생", "25"),
        454: ("농어촌학생", "2"),
        455: ("기초생활/차상위", "1"),
    }

    for uid, (track, quota) in expected.items():
        row = _row(uid)
        raw = _json_field(row, "raw_json")
        score_logic = _json_field(row, "score_logic_json")
        meta = _json_field(row, "admission_meta_json")

        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["department"] == "태권도학과"
        assert row["admission_track"] == track
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert meta["quota"] == quota
        assert score_logic["formula_key"] == "NAZARETH_2027_TAEKWONDO_INTERVIEW300_PRACTICAL700"
        assert score_logic["calculation_scope"] == "interview_practical_no_student_record"


def test_nazareth_taekwondo_uses_interview300_practical700_without_transcript():
    result = calculate(_row(453), [], {"interview_score": 280, "practical_score": 650})

    assert result.status == "ready"
    assert result.formula_key == "NAZARETH_2027_TAEKWONDO_INTERVIEW300_PRACTICAL700"
    assert result.record_score == 280.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 930.0
    assert result.reflected_average_grade is None


def test_nazareth_second_grade_maps_to_96_points():
    result = calculate(_row(107), _subjects(2), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 2.0
    assert result.record_score == 96.0
    assert result.full_practical_total == 996.0


def test_nazareth_practical_raw_event_scores_scale_to_900():
    result = calculate(_row(106), _subjects(), {"practical_event_scores": [35, 25, 30]})
    assert result.status == "ready"
    assert result.full_practical_total == 1000.0


def test_nazareth_graduating_applicant_ignores_third_grade_second_semester():
    subjects = _subjects(1)
    subjects.extend([Subject(3, 2, "국어", "국어3-2", 3, 9), Subject(3, 2, "영어", "영어3-2", 3, 9), Subject(3, 2, "수학", "수학3-2", 3, 9)])
    result = calculate(_row(108), subjects, {})
    assert result.reflected_average_grade == 1.0
    assert result.record_score == 100.0


def test_nazareth_graduate_applicant_includes_third_grade_second_semester():
    subjects = _subjects(1)
    subjects.extend([Subject(3, 2, "국어", "국어3-2", 3, 9), Subject(3, 2, "영어", "영어3-2", 3, 9), Subject(3, 2, "수학", "수학3-2", 3, 9)])
    result = calculate(_row(108), subjects, {"is_graduate": True})
    assert result.reflected_average_grade == 2.4
    assert result.record_score == 96.0


def test_nazareth_school_violence_deducts_total_with_cap():
    result = calculate(_row(108), _subjects(), {"school_violence_measures": [8, 9]})
    assert result.status == "ready"
    assert result.record_score == 100.0
    assert result.full_practical_total == 950.0


if __name__ == "__main__":
    for test in [
        test_nazareth_official_source_pdf_is_canonical_2027_susi,
        test_nazareth_rural_rehab_sports_quota_and_eligibility_match_official_guide,
        test_nazareth_general_rehab_sports_quota_matches_official_guide,
        test_nazareth_general_uses_record100_practical900,
        test_nazareth_second_grade_maps_to_96_points,
        test_nazareth_practical_raw_event_scores_scale_to_900,
        test_nazareth_graduating_applicant_ignores_third_grade_second_semester,
        test_nazareth_graduate_applicant_includes_third_grade_second_semester,
        test_nazareth_school_violence_deducts_total_with_cap,
    ]:
        test()
    print("nazareth_formula_tests_ok")
