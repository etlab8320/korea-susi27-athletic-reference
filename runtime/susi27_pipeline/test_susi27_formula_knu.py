from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA = "9a5af3da045059b5b856ed681cc4378aa25a5097c92bf1e5460bbe20b1b206bd"
OFFICIAL_TEXT_SHA = "4ada0c3c03b76c08dee38bd71ffbf08ffed8746e993df547cb6c1143e78829c4"
KNU_SOURCE_ROWS = tuple(str(uid) for uid in range(22, 36))


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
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


def _json(row, key):
    return json.loads(row[key])


def _subjects():
    return [
        Subject(1, 1, "국어", "국어", 4, 1),
        Subject(1, 1, "수학", "수학", 4, 1),
        Subject(1, 1, "영어", "영어", 4, 1),
        Subject(1, 1, "사회", "사회", 3, 1),
        Subject(1, 1, "한국사", "한국사", 3, 1),
    ]


def test_knu_current_sources_match_fetched_official_files():
    pairs = [
        (
            Path("source_files/pdfs_official/경북대학교/2027_경북대학교_수시모집요강.pdf"),
            Path("verify_27_audit/fetched_pdfs/경북대학교.pdf"),
            OFFICIAL_PDF_SHA,
        ),
        (
            Path("texts/pdfs_official__경북대학교__2027_경북대학교_수시모집요강.txt"),
            Path("verify_27_audit/fetched_pdfs/경북대학교.txt"),
            OFFICIAL_TEXT_SHA,
        ),
    ]
    for active_path, fetched_path, expected_sha in pairs:
        active = active_path.read_bytes()
        fetched = fetched_path.read_bytes()
        assert active == fetched
        assert hashlib.sha256(active).hexdigest() == expected_sha


def test_knu_db_rows_are_locked_to_official_source_hashes():
    for uid in KNU_SOURCE_ROWS:
        row = _row(uid)
        for key in ("score_logic_json", "school_info_json"):
            payload = _json(row, key)
            assert payload["official_pdf_sha256"] == OFFICIAL_PDF_SHA
            assert payload["official_text_sha256"] == OFFICIAL_TEXT_SHA


def test_knu_social_integration_current_db_matches_eligible_paths():
    row = _row(28)
    raw = _json(row, "raw_json")
    eligibility = _json(row, "eligibility_json")
    assert raw["전형명"] == "사회통합"
    assert raw["체육고"] == "O"
    assert raw["특성화고"] == "O"
    assert eligibility["sports_high_school"] == "O"
    assert eligibility["specialized_vocational_high_school"] == "O"
    assert eligibility["normalized"]["체육고"] is True
    assert eligibility["normalized"]["특성화고"] is True


def test_knu_athlete_stage1_and_stage2_metadata_are_official():
    for uid in (25, 31):
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        attendance_logic = _json(row, "attendance_logic_json")
        assert raw["전형명"] == "특기자(체육)"
        assert raw["1단계배수"] == "4"
        assert raw["1단계학생부"] == ""
        assert raw["1단계기타"] == "100"
        assert raw["2단계기타"] == "60"
        assert raw["2단계내신"] == "20"
        assert raw["2단계면접"] == "20"
        assert score_logic["stage_weights"]["stage1_other"] == "100"
        assert score_logic["stage_weights"]["stage2_other"] == "60"
        assert score_logic["components"][0] == {
            "full_score": 300,
            "name": "입상실적",
            "weight": "60%",
        }
        assert attendance_logic["full_score"] == 50


def test_knu_rural_quota_and_non_calculation_status():
    row = _row(27)
    raw = _json(row, "raw_json")
    assert row["quota"] == "2"
    assert raw["정원"] == "2"
    assert raw["체육고"] == "X"
    assert raw["검정고시"] == "X"
    result = calculate(row, _subjects(), {})
    assert result.status == "non_calculation_track"
    assert result.formula_key == "KNU_2027_STUDENT_RECORD_DOCUMENT_REVIEW_100"


def test_knu_course_excellence_minimum_csat_and_formula():
    row = _row(26)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    result = calculate(row, _subjects(), {})
    assert raw["수능최저"] == "O"
    assert raw["최저기준"] == "상위 2개 영역 등급 합 5 이내, 한국사 응시"
    assert score_logic["minimum_csat"] == {
        "detail": "상위 2개 영역 등급 합 5 이내, 한국사 응시",
        "has_minimum": "O",
    }
    assert result.status == "ready"
    assert result.formula_key == "KNU_2027_STUDENT_COURSE400_COMPLETION_REVIEW100"
    assert result.record_score == 400.0
    assert result.full_practical_total == 500.0


def test_knu_athlete_formula_keeps_attendance_separate():
    result = calculate(_row(31), _subjects(), {"unexcused_absence_days": 4})
    assert result.status == "ready"
    assert result.formula_key == "KNU_2027_ATHLETE_COURSE50_ATTENDANCE50_AWARD300_INTERVIEW100"
    assert result.record_full_score == 100.0
    assert result.practical_full_score == 400.0
    assert result.record_score == 97.0
    assert result.full_practical_total == 497.0


if __name__ == "__main__":
    for test in [
        test_knu_current_sources_match_fetched_official_files,
        test_knu_db_rows_are_locked_to_official_source_hashes,
        test_knu_social_integration_current_db_matches_eligible_paths,
        test_knu_athlete_stage1_and_stage2_metadata_are_official,
        test_knu_rural_quota_and_non_calculation_status,
        test_knu_course_excellence_minimum_csat_and_formula,
        test_knu_athlete_formula_keeps_attendance_separate,
    ]:
        test()
    print("knu_formula_tests_ok")
