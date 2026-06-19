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
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid=389):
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


def _json(value):
    return json.loads(value or "{}")


def _subjects(grades):
    groups = ["국어", "영어", "수학", "사회", "과학"]
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    rows = []
    for idx, rank in enumerate(grades):
        grade, semester = terms[idx % len(terms)]
        rows.append(Subject(grade, semester, groups[idx % len(groups)], f"과목{idx}", 1, rank))
    return rows


def _graduate_subjects():
    rows = _subjects([1] * 11 + [9])
    rows.append(Subject(3, 2, "국어", "졸업자3-2고점", 1, 1))
    return rows


def test_hanshin_official_pdf_and_ocr_source_are_preserved():
    active_pdf = Path("source_files/pdfs_official/한신대학교/2027_한신대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/한신대학교.pdf")
    active_text = Path("texts/pdfs_official__한신대학교__2027_한신대학교_수시모집요강.txt")
    ocr_text = Path("verify_27_audit/db_sync_codex/ocr_texts/한신대학교_official_ocr_20260611.txt")
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == hashlib.sha256(fetched_pdf.read_bytes()).hexdigest()
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == hashlib.sha256(ocr_text.read_bytes()).hexdigest()


def test_hanshin_perfect_record_and_practical_total():
    result = calculate(_row(), _subjects([1] * 12), {})
    assert result.status == "ready"
    assert result.record_score == 450.0
    assert result.record_full_score == 450.0
    assert result.practical_full_score == 550.0
    assert result.full_practical_total == 1000.0
    assert result.formula_key == "HANSHIN_2027_PE_RECORD450_PRACTICAL550"


def test_hanshin_rounding_and_low_grade_table():
    result = calculate(_row(), _subjects([1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2, 3]), {})
    assert result.status == "ready"
    assert result.record_score == 414.7515
    assert result.full_practical_total == 964.75


def test_hanshin_requires_twelve_subjects():
    result = calculate(_row(), _subjects([1] * 11), {})
    assert result.status == "hanshin_insufficient_reflected_subjects"
    assert result.record_score is None


def test_hanshin_school_violence_deducts_from_total_score():
    result = calculate(_row(), _subjects([1] * 12), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.record_score == 450.0
    assert result.practical_full_score == 550.0
    assert result.full_practical_total == 980.0


def test_hanshin_graduate_context_includes_grade3_semester2():
    current = calculate(_row(), _graduate_subjects(), {})
    graduate = calculate(_row(), _graduate_subjects(), {"is_graduate": True})

    assert current.status == "ready"
    assert current.record_score == 431.2485
    assert graduate.status == "ready"
    assert graduate.record_score == 450.0
    assert any(item["subject"] == "졸업자3-2고점" for item in graduate.selected_subjects)


def test_hanshin_current_db_matches_official_formula_metadata():
    row = _row()
    raw = _json(row["raw_json"])
    score_logic = _json(row["score_logic_json"])
    practical = _json(row["practical_events_json"])
    calc_test = _json(row["calculation_test_json"])
    assert raw["정원"] == "22"
    assert raw["2단계내신"] == "45"
    assert raw["2단계실기"] == "55"
    assert raw["기타과목반영"] == "X"
    assert raw["내신진로"] == "X"
    assert raw["N학년비율"] == "3-1"
    assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
        "450",
        "445.5",
        "441",
        "436.5",
        "432",
        "427.5",
        "423",
        "360",
        "225",
    ]
    assert score_logic["stage_weights"]["stage2_record"] == "45"
    assert score_logic["stage_weights"]["stage2_practical"] == "55"
    assert score_logic["semester_weights"]["N학년"] == "3-1"
    assert score_logic["semester_weights"]["졸업자"] == "전학년 성적 반영"
    assert score_logic["grade_points"]["8"] == "360"
    assert [event["name"] for event in practical["events"]] == ["제자리멀리뛰기", "메디신볼던지기", "20m왕복달리기"]
    assert practical["practical_full_score"] == "550"
    assert practical["practical_weight_percent"] == "55"
    assert calc_test["sample_output"]["expected_total_score"] == "1000.0"


if __name__ == "__main__":
    for test in [
        test_hanshin_official_pdf_and_ocr_source_are_preserved,
        test_hanshin_perfect_record_and_practical_total,
        test_hanshin_rounding_and_low_grade_table,
        test_hanshin_requires_twelve_subjects,
        test_hanshin_school_violence_deducts_from_total_score,
        test_hanshin_current_db_matches_official_formula_metadata,
    ]:
        test()
    print("hanshin_formula_tests_ok")
