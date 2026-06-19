from dataclasses import dataclass
import hashlib
import json
import sqlite3
from pathlib import Path

from susi27_university_formula_plugins import calculate


CANONICAL_PDF = "source_files/pdfs_official/동아대학교/2027_동아대학교_수시모집요강.pdf"
CANONICAL_TEXT = (
    "/Users/etlab/.miho/discord/guilds/1507988396235296778/channels/"
    "10___1508422955460198420/threads/thread__1513557600497565696/work/"
    "susi27_pipeline/texts/pdfs_official__동아대학교__2027_동아대학교_수시모집요강.txt"
)
OFFICIAL_PDF_SHA256 = "c6ca47b863cfb04ae2645524cfae51322911013a08440f2d1175d8850ee3c6f9"
EXPECTED_FORMULA_KEYS = {
    "174": "DONGA_2027_ATHLETICS_RECORD400_PRACTICAL600",
    "175": "DONGA_2027_NON_CALCULATION_TRACK",
    "176": "DONGA_2027_NON_CALCULATION_TRACK",
    "178": "DONGA_2027_NON_CALCULATION_TRACK",
}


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
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _perfect_subjects():
    subjects = []
    for category in ["국어", "영어", "수학", "사회"]:
        for index in range(3):
            subjects.append(Subject(1, index % 2 + 1, category, f"{category}{index}"))
    return subjects


def test_donga_athletics_full_score_with_all_grade1_bonus():
    result = calculate(_row(174), _perfect_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "DONGA_2027_ATHLETICS_RECORD400_PRACTICAL600"


def test_donga_formula_keys_minimum_csat_and_selection_metadata_are_normalized():
    for uid, formula_key in EXPECTED_FORMULA_KEYS.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False

    athletics_logic = _json(_row(174), "score_logic_json")
    assert athletics_logic["max_career_subjects"] == 2
    assert athletics_logic["credit_weighted"] is False


def test_donga_uses_top12_and_limits_career_subjects_to_two():
    subjects = [Subject(1, 1, "국어", f"국어{i}", 3, 4) for i in range(12)]
    subjects.extend([
        Subject(2, 1, "영어", "진로A1", 2, None, "A"),
        Subject(2, 1, "영어", "진로A2", 2, None, "A"),
        Subject(2, 1, "영어", "진로A3", 2, None, "A"),
    ])
    result = calculate(_row(174), subjects, {})
    assert result.status == "ready"
    assert result.record_score == 366.0
    selected_career = [item for item in result.selected_subjects if item.get("source") == "career_achievement"]
    assert len(selected_career) == 2


def test_donga_missing_subjects_are_lowest_grade9():
    result = calculate(_row(174), [Subject(1, 1, "국어", "국어", 3, 1)], {})
    assert result.status == "ready"
    assert result.record_score == 253.0
    filler_count = sum(1 for item in result.selected_subjects if item.get("source") == "official_missing_subject_lowest_grade9")
    assert filler_count == 11


def test_donga_practical_input_and_school_violence_deduction():
    attendance = {"practical_event_scores": {"25M 왕복달리기": 285, "메디신볼던지기": 270}, "school_violence_measure": 8}
    result = calculate(_row(174), _perfect_subjects(), attendance)
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.full_practical_total == 855.0


def test_donga_holistic_tracks_are_not_auto_calculated():
    for uid in (175, 176, 178):
        result = calculate(_row(uid), _perfect_subjects(), {})
        assert result.status == "non_calculation_track"
    assert result.formula_key == "DONGA_2027_NON_CALCULATION_TRACK"


def test_donga_canonical_source_pdf_matches_official_refetch():
    assert _sha256(CANONICAL_PDF) == OFFICIAL_PDF_SHA256
    for uid in [174, 175, 176, 178]:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["pdf_rel_path"] == CANONICAL_PDF
        assert row["text_path"] == CANONICAL_TEXT
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256


def test_donga_current_db_matches_official_quota_and_stage_metadata():
    expected = {
        174: ("예체능우수자", "19"),
        175: ("기회균형대상자", "2"),
        176: ("잠재능력우수자", "14"),
        178: ("학교생활우수자", "13"),
    }
    for uid, (track, quota) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        admission_meta = _json(row, "admission_meta_json")
        assert row["department"] == "체육학과"
        assert row["admission_track"] == track
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert admission_meta["quota"] == quota

    potential = _row(176)
    raw = _json(potential, "raw_json")
    admission_meta = _json(potential, "admission_meta_json")
    score_logic = _json(potential, "score_logic_json")
    assert raw["1단계배수"] == "5"
    assert admission_meta["stage1"]["multiple"] == "5"
    assert score_logic["stage_weights"]["stage1_multiplier"] == "5"

    athletics = _row(174)
    raw = _json(athletics, "raw_json")
    score_logic = _json(athletics, "score_logic_json")
    assert raw["기타과목반영"] == "X"
    assert score_logic["subject_flags"]["기타"] == ""
    assert score_logic["subject_flags"]["한국사"] == "O"


if __name__ == "__main__":
    for test in [
        test_donga_canonical_source_pdf_matches_official_refetch,
        test_donga_current_db_matches_official_quota_and_stage_metadata,
        test_donga_athletics_full_score_with_all_grade1_bonus,
        test_donga_uses_top12_and_limits_career_subjects_to_two,
        test_donga_missing_subjects_are_lowest_grade9,
        test_donga_practical_input_and_school_violence_deduction,
        test_donga_holistic_tracks_are_not_auto_calculated,
    ]:
        test()
    print("donga_formula_tests_ok")
