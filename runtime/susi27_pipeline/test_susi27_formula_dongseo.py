from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


EXPECTED_TEXT_SHA256 = "7f05c1931eba6de3067f82f400318c57d1a49dab1cb59cf6d97c99725a1ca32e"
EXPECTED_PDF_SHA256 = "145675508956b80e0550d53762ef6f094829236ae852a3fe9b4ac159564774fd"
SOURCE_ROWS = tuple(str(uid) for uid in range(162, 174))
EXPECTED_FORMULA_KEYS = {
    "162": "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE",
    "163": "DONGSEO_2027_GENERAL_RECORD1000",
    "164": "DONGSEO_2027_PRACTICAL_TOP10(3RANK+7CAREERMAX2)_GRADEPOINT20BASE_TO_3_1",
    "165": "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE",
    "166": "DONGSEO_2027_INTERVIEW_RECORD700_INTERVIEW300",
    "167": "DONGSEO_2027_NON_CALCULATION_TRACK",
    "168": "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE",
    "169": "DONGSEO_2027_GENERAL_RECORD1000",
    "170": "DONGSEO_2027_PRACTICAL_TOP10(3RANK+7CAREERMAX2)_GRADEPOINT20BASE_TO_3_1",
    "171": "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE",
    "172": "DONGSEO_2027_INTERVIEW_RECORD700_INTERVIEW300",
    "173": "DONGSEO_2027_NON_CALCULATION_TRACK",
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


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.eligibility_json,
               c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _perfect_transcript():
    rows = []
    for idx, group in enumerate(["국어", "영어", "수학", "사회", "과학", "체육", "예술", "기타"]):
        rows.append(Subject(1 + idx // 4, 1 + idx % 2, group, f"{group}{idx}", 1, 1))
    rows.append(Subject(2, 1, "국어", "진로국어", 1, None, "A"))
    rows.append(Subject(2, 2, "영어", "진로영어", 1, None, "A"))
    return rows


def test_dongseo_active_text_is_official_fetch_text():
    active = Path("texts/pdfs_official__동서대학교__2027_동서대학교_수시모집요강.txt")
    fetched = Path("verify_27_audit/fetched_pdfs/동서대학교.txt")
    pdf = Path("verify_27_audit/fetched_pdfs/동서대학교.pdf")
    assert hashlib.sha256(active.read_bytes()).hexdigest() == hashlib.sha256(fetched.read_bytes()).hexdigest()
    assert hashlib.sha256(active.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256


def test_dongseo_db_rows_are_locked_to_official_source_hashes():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row[key])
            assert payload["official_pdf_sha256"] == EXPECTED_PDF_SHA256
            assert payload["official_text_sha256"] == EXPECTED_TEXT_SHA256


def test_dongseo_formula_keys_and_minimum_csat_are_normalized():
    for uid, formula_key in EXPECTED_FORMULA_KEYS.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        eligibility = _json(row["eligibility_json"])

        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_dongseo_general_course_rejects_specialized_vocational_high_school():
    for uid in (163, 169):
        row = _row(uid)
        raw = _json(row["raw_json"])
        eligibility = _json(row["eligibility_json"])
        assert row["admission_track"] == "교과"
        assert raw["특성화고"] == "X"
        assert eligibility["specialized_vocational_high_school"] == "X"
        assert eligibility["normalized"]["특성화고"] is False


def test_dongseo_highschool_life_rows_are_not_in_official_recruitment_table():
    for uid in [162, 168]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        attendance_logic = _json(row["attendance_logic_json"])
        result = calculate(row, _perfect_transcript(), {"unexcused_absence_days": 0})
        assert row["source_status"] == "not_in_2027_official_guide"
        assert row["q_status"] == "non_calculation_track"
        assert raw["정원"] == "0"
        assert raw["2단계내신"] == ""
        assert raw["내신교과"] == ""
        assert raw["내신출결"] == ""
        assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
        assert "고교생활우수자 열은 -" in raw["codex_not_in_2027_official_guide"]["reason"]
        assert score_logic["calculation_scope"] == "not_in_2027_official_guide"
        assert score_logic["grade_points"] == {}
        assert attendance_logic["calculation_status"] == "not_in_2027_official_guide"
        assert result.status == "non_calculation_track"
        assert result.formula_key == "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE"


def test_dongseo_practical_track_preserves_200_800_split():
    result = calculate(_row(164), _perfect_transcript(), {})
    assert result.status == "ready"
    assert result.formula_key == EXPECTED_FORMULA_KEYS["164"]
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0


def test_dongseo_practical_event_names_match_official_text():
    for uid in [164, 170]:
        events = _json(_row(uid)["practical_events_json"])["events"]
        assert [event["name"] for event in events] == ["메디신볼 던지기", "Z자 달리기", "제자리멀리뛰기"]
        assert [event["full_score"] for event in events] == [100, 100, 100]


def test_dongseo_student_interview_rows_keep_recruitment_numbers():
    expected = {
        166: ("운동처방학과", "5"),
        172: ("체육학과", "3"),
    }
    for uid, (department, quota) in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        assert row["department"] == department
        assert row["admission_track"] == "학생부면접"
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert raw["2단계내신"] == "70"
        assert raw["2단계면접"] == "30"


def test_dongseo_not_in_official_guide_stays_blocked():
    result = calculate(_row(165), _perfect_transcript(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE"


def test_dongseo_student_comprehensive_rows_are_qualitative_only():
    for uid in [167, 173]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        calc_test = _json(row["calculation_test_json"])
        assert row["q_status"] == "non_calculation_track"
        assert raw["2단계내신"] == ""
        assert raw["2단계기타"] == "100"
        assert raw["서류평가"] == "100"
        assert raw["정성평가"] == "O"
        assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
        assert score_logic["calculation_scope"] == "non_calculation_track"
        assert score_logic["grade_points"] == {}
        assert score_logic["documented_formula"] == "학생부종합 전형: 서류 100%(정성평가), 교과점수 자동 산출 대상 아님"
        assert calc_test["sample_output"]["expected_total_score"] is None


def test_dongseo_not_in_official_guide_rows_do_not_expose_stale_scores():
    for uid in [162, 165, 168, 171]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        assert row["source_status"] == "not_in_2027_official_guide"
        assert raw["정원"] == "0"
        assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
        assert score_logic["calculation_scope"] == "not_in_2027_official_guide"
        assert score_logic["grade_points"] == {}


if __name__ == "__main__":
    for test in [
        test_dongseo_active_text_is_official_fetch_text,
        test_dongseo_db_rows_are_locked_to_official_source_hashes,
        test_dongseo_general_course_rejects_specialized_vocational_high_school,
        test_dongseo_highschool_life_rows_are_not_in_official_recruitment_table,
        test_dongseo_practical_track_preserves_200_800_split,
        test_dongseo_practical_event_names_match_official_text,
        test_dongseo_student_interview_rows_keep_recruitment_numbers,
        test_dongseo_not_in_official_guide_stays_blocked,
        test_dongseo_student_comprehensive_rows_are_qualitative_only,
        test_dongseo_not_in_official_guide_rows_do_not_expose_stale_scores,
    ]:
        test()
    print("dongseo_formula_tests_ok")
