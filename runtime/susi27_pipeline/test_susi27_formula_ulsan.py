from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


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


def _row(university_id="303"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (university_id,)).fetchone())


def _json(row, key):
    return json.loads(row[key])


def _perfect_subjects():
    regular = [
        Subject(1, 1, "국어", "국어1", rank_grade=1),
        Subject(1, 2, "국어", "국어2", rank_grade=1),
        Subject(1, 1, "수학", "수학1", rank_grade=1),
        Subject(1, 2, "수학", "수학2", rank_grade=1),
        Subject(1, 1, "영어", "영어1", rank_grade=1),
        Subject(1, 2, "영어", "영어2", rank_grade=1),
    ]
    career = [
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement="A"),
        Subject(2, 1, "수학", "진로수학", rank_grade=None, achievement="A"),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement="A"),
    ]
    return regular + career


def test_ulsan_full_score_for_regular_track():
    result = calculate(_row("303"), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "ULSAN_2027_SPORTS_RECORD400_PRACTICAL600"


def test_ulsan_same_formula_for_rural_track():
    result = calculate(_row("298"), _perfect_subjects(), {"practical_score": 591})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.practical_full_score == 591.0
    assert result.full_practical_total == 991.0


def test_ulsan_common_band_and_attendance_are_separate_components():
    subjects = [
        Subject(1, 1, "국어", "국어1", rank_grade=2),
        Subject(1, 2, "국어", "국어2", rank_grade=2),
        Subject(1, 1, "수학", "수학1", rank_grade=2),
        Subject(1, 2, "수학", "수학2", rank_grade=3),
        Subject(1, 1, "영어", "영어1", rank_grade=3),
        Subject(1, 2, "영어", "영어2", rank_grade=3),
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement="A"),
        Subject(2, 1, "수학", "진로수학", rank_grade=None, achievement="B"),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement="C"),
    ]
    attendance = {"unexcused_absence_days": 1, "practical_event_scores": [200, 197, 194]}
    result = calculate(_row("303"), subjects, attendance)
    assert result.status == "ready"
    assert result.reflected_average_grade == 2.5
    assert result.record_score == 395.0
    assert result.practical_full_score == 591.0
    assert result.full_practical_total == 986.0


def test_ulsan_subject_limits_and_one_credit_exclusion():
    subjects = [
        Subject(1, 1, "국어", "국어1", 2, 1),
        Subject(1, 2, "국어", "국어2", 2, 1),
        Subject(2, 1, "국어", "국어3제한", 2, 1),
        Subject(1, 1, "사회", "사회1", 2, 1),
        Subject(1, 2, "과학", "과학1", 2, 1),
        Subject(2, 1, "사회", "사회2제한", 2, 1),
        Subject(1, 1, "수학", "수학1", 2, 2),
        Subject(1, 2, "수학", "수학2", 2, 2),
        Subject(1, 1, "영어", "영어1", 1, 1),
        Subject(1, 2, "영어", "영어2", 2, 2),
        Subject(2, 1, "영어", "영어3", 2, 2),
    ] + [
        Subject(2, 1, "국어", "진로국어", rank_grade=None, achievement="A"),
        Subject(2, 1, "수학", "진로수학", rank_grade=None, achievement="A"),
        Subject(2, 1, "영어", "진로영어", rank_grade=None, achievement="A"),
    ]
    result = calculate(_row("303"), subjects, {})
    used = [item["subject"] for item in result.selected_subjects if item.get("converted_grade")]
    assert "국어3제한" not in used
    assert "사회2제한" not in used
    assert "영어1" not in used
    assert len([name for name in used if name.startswith("국어")]) == 2


def test_ulsan_school_violence_whole_track_column():
    result = calculate(_row("303"), _perfect_subjects(), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.full_practical_total == 950.0


def test_ulsan_current_sources_match_fetched_official_files():
    pairs = [
        (
            Path("source_files/pdfs_official/울산대학교/2027_울산대학교_수시모집요강.pdf"),
            Path("verify_27_audit/fetched_pdfs/울산대학교.pdf"),
            "088f9a95172b233f10e3291dd81dfbbdd7263b0f48a735cacaec918d43213d8e",
        ),
        (
            Path("texts/pdfs_official__울산대학교__2027_울산대학교_수시모집요강.txt"),
            Path("verify_27_audit/fetched_pdfs/울산대학교.txt"),
            "e7f17b0b391742db94892392f7f333ad5e422262f3a5ac7c773e4892821742b4",
        ),
    ]
    for active_path, fetched_path, expected_sha in pairs:
        active = active_path.read_bytes()
        fetched = fetched_path.read_bytes()
        assert active == fetched
        assert hashlib.sha256(active).hexdigest() == expected_sha


def test_ulsan_current_db_matches_official_admission_metadata():
    rural = _row("298")
    regular = _row("303")
    rural_raw = _json(rural, "raw_json")
    regular_raw = _json(regular, "raw_json")

    assert rural["admission_track"] == "예체능(농어촌학생) 특별전형"
    assert rural["quota"] == "5"
    assert rural_raw["전형명"] == "예체능(농어촌학생) 특별전형"
    assert rural_raw["정원"] == "5"
    assert rural_raw["검정고시"] == "X"
    assert rural_raw["체육고"] == "X"
    assert regular["admission_track"] == "예체능"
    assert regular["quota"] == "32"
    assert regular_raw["정원"] == "32"


def test_ulsan_current_db_matches_official_score_metadata():
    for university_id in ("298", "303"):
        row = _row(university_id)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        attendance_logic = _json(row, "attendance_logic_json")
        practical_events = _json(row, "practical_events_json")
        calculation_test = _json(row, "calculation_test_json")

        assert raw["2단계내신"] == "40"
        assert raw["2단계실기"] == "60"
        assert raw["내신교과"] == "90"
        assert raw["내신출결"] == "10"
        assert raw["실기만점"] == "600"
        assert raw["1등급점수"] == "320"
        assert raw["2등급점수"] == "318"
        assert raw["3등급점수"] == "315.5"
        assert raw["4등급점수"] == "313"
        assert raw["5등급점수"] == "308"
        assert raw["6등급점수"] == "304"
        assert raw["7등급점수"] == "300"
        assert raw["8등급점수"] == "297.5"
        assert raw["9등급점수"] == "0"

        assert score_logic["grade_points"]["2"] == "318"
        assert score_logic["grade_points"]["3"] == "315.5"
        assert score_logic["student_record_components"] == {
            "common_regular": "320",
            "career": "40",
            "attendance": "40",
            "record_total": "400",
        }
        assert score_logic["sample_output"]["expected_total_score"] == "1000"
        assert attendance_logic["calculation_status"] == "separate_attendance_component"
        assert attendance_logic["attendance_full_score"] == "40"
        assert attendance_logic["score_table_sports_arts"]["0일"] == 40
        assert attendance_logic["score_table_sports_arts"]["21일 이상"] == 0
        assert [event["name"] for event in practical_events["events"]] == [
            "메디신볼 던지기",
            "제자리 멀리뛰기",
            "Z-런",
        ]
        assert practical_events["practical_full_score"] == "600"
        assert calculation_test["plugin_record_score"] == 400.0
        assert calculation_test["plugin_full_practical_total"] == 1000.0


if __name__ == "__main__":
    for test in [
        test_ulsan_full_score_for_regular_track,
        test_ulsan_same_formula_for_rural_track,
        test_ulsan_common_band_and_attendance_are_separate_components,
        test_ulsan_subject_limits_and_one_credit_exclusion,
        test_ulsan_school_violence_whole_track_column,
        test_ulsan_current_sources_match_fetched_official_files,
        test_ulsan_current_db_matches_official_admission_metadata,
        test_ulsan_current_db_matches_official_score_metadata,
    ]:
        test()
    print("ulsan_formula_tests_ok")
