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
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    course_type: object = None


def _row(uid):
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
    return dict(con.execute(query, (str(uid),)).fetchone())


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json(row, key):
    return json.loads(row[key] or "{}")


def _regular_subjects(grade=1):
    return [
        Subject(1, 1, "국어", "국어", 3, grade),
        Subject(1, 1, "수학", "수학", 3, grade),
        Subject(1, 2, "영어", "영어", 3, grade),
        Subject(2, 1, "사회", "사회", 3, grade),
        Subject(2, 2, "한국사", "한국사", 3, grade),
    ]


def test_korea_general_full_score_without_career_subjects():
    result = calculate(_row(92), _regular_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "KOREA_SEJONG_2027_STUDENT_RECORD1000_GENERAL"


def test_korea_official_source_hashes_are_locked():
    assert _sha256("source_files/pdfs_official/고려대학교/2027_고려대학교_수시모집요강.pdf") == "3da74c2404df106138b6028092792dae973d96488f1381d06e444ee330d8c52e"
    assert _sha256("texts/pdfs_official__고려대학교__2027_고려대학교_수시모집요강.txt") == "bb405fed4ec0686195129c713cca474eccb31c10785a569b552f3660e9d9490b"


def test_korea_general_minimum_csat_matches_official_guide():
    row = _row(92)
    raw = _json(row, "raw_json")
    score_logic = _json(row, "score_logic_json")
    official = "국어, 수학, 영어, 탐구(상위 1과목) 중 2개 영역 등급 합이 6등급 이내"

    assert raw["수능최저"] == "O"
    assert raw["최저기준"] == official
    assert raw["2단계내신"] == "100"
    assert raw["2단계기타"] == ""
    assert raw["1등급점수"] == "1000"
    assert score_logic["formula_key"] == "KOREA_SEJONG_2027_STUDENT_RECORD1000_GENERAL"
    assert score_logic["minimum_csat"] == {"has_minimum": "O", "detail": official}
    assert score_logic["stage_weights"]["stage2_record"] == "100"
    assert score_logic["stage_weights"]["stage2_other"] == ""
    assert score_logic["grade_points"] == {
        "1": "1000", "2": "990", "3": "980", "4": "950", "5": "900",
        "6": "700", "7": "500", "8": "250", "9": "0",
    }


def test_korea_general_uses_regular_90_and_career_10():
    subjects = [
        Subject(1, 1, "국어", "국어", 3, 2, "E", "공통"),
        Subject(1, 1, "수학", "수학", 2, 4, "E", "일반선택"),
        Subject(2, 1, "영어", "진로영어", 1, None, "A", "진로선택"),
        Subject(2, 1, "사회", "진로사회", 1, None, "C", "진로선택"),
    ]
    result = calculate(_row(92), subjects, {})
    assert result.status == "ready"
    assert result.record_score == 971.6
    assert result.full_practical_total == 971.6


def test_korea_general_excludes_science_for_pe_track():
    subjects = [Subject(1, 1, "과학", "과학", 3, 1), Subject(1, 1, "국어", "국어", 3, 5)]
    result = calculate(_row(92), subjects, {})
    assert result.status == "ready"
    assert result.record_score == 900.0
    assert len([item for item in result.selected_subjects if item.get("source") == "regular_rank_grade"]) == 1


def test_korea_school_violence_is_individual_total_deduction():
    result = calculate(_row(92), _regular_subjects(), {"school_violence_measures": [2, 5]})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.full_practical_total == 900.0


def test_korea_qualitative_tracks_are_not_auto_calculated():
    for uid in (93, 94, 95, 96, 97, 98):
        score_logic = _json(_row(uid), "score_logic_json")
        result = calculate(_row(uid), _regular_subjects(), {})
        expected_minimum = (
            {"has_minimum": "O", "detail": "국어, 수학, 영어, 탐구(상위 1과목) 중 2개 영역 등급 합이 6등급 이내"}
            if uid == 95
            else {"has_minimum": "X", "detail": "없음"}
        )
        assert score_logic["formula_key"] == "KOREA_SEJONG_2027_NON_CALCULATION_TRACK"
        assert score_logic["minimum_csat"] == expected_minimum
        assert result.status == "non_calculation_track"
        assert result.formula_key == "KOREA_SEJONG_2027_NON_CALCULATION_TRACK"


def test_korea_non_calculation_tracks_preserve_official_stage_weights():
    expected = {
        94: {
            "stage1_multiplier": "3", "stage1_other": "100", "stage1_student_record": "",
            "stage2_other": "60", "stage2_interview": "40", "stage2_practical": "0", "stage2_record": "",
        },
        95: {
            "stage1_multiplier": "", "stage1_other": "", "stage1_student_record": "",
            "stage2_other": "100", "stage2_interview": "", "stage2_practical": "0", "stage2_record": "",
        },
        96: {
            "stage1_multiplier": "3", "stage1_other": "100", "stage1_student_record": "",
            "stage2_other": "60", "stage2_interview": "40", "stage2_practical": "0", "stage2_record": "",
        },
    }
    for uid, stage_weights in expected.items():
        score_logic = _json(_row(uid), "score_logic_json")
        assert score_logic["stage_weights"] == stage_weights

    logic95 = _json(_row(95), "score_logic_json")
    assert logic95["minimum_csat"] == {
        "has_minimum": "O",
        "detail": "국어, 수학, 영어, 탐구(상위 1과목) 중 2개 영역 등급 합이 6등급 이내",
    }


if __name__ == "__main__":
    for test in [
        test_korea_general_full_score_without_career_subjects,
        test_korea_official_source_hashes_are_locked,
        test_korea_general_minimum_csat_matches_official_guide,
        test_korea_general_uses_regular_90_and_career_10,
        test_korea_general_excludes_science_for_pe_track,
        test_korea_school_violence_is_individual_total_deduction,
        test_korea_qualitative_tracks_are_not_auto_calculated,
        test_korea_non_calculation_tracks_preserve_official_stage_weights,
    ]:
        test()
    print("korea_formula_tests_ok")
