from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "d22b1e53ee42d4b7521499dfb034d307e169dbff36341782c6512b2fa9587234"
OFFICIAL_TEXT_SHA256 = "2ce19fb834b48dbeb97e0a75a7b02cc820030b327e7ead3266b2aae836f1b9e9"
KMOU_UIDS = ("379", "380", "381", "382")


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
               c.normalization_status_json, c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1, include_career=True):
    rows = []
    for category in ["국어", "영어", "수학", "사회", "한국사"]:
        rows.append(Subject(1, 1, category, f"{category}1", 3, rank_grade))
        rows.append(Subject(2, 1, category, f"{category}2", 3, rank_grade))
    if include_career:
        rows.extend([
            Subject(2, 1, "국어", "심화국어", 2, None, "A"),
            Subject(2, 1, "영어", "영어권문화", 2, None, "A"),
            Subject(3, 1, "수학", "기하", 2, None, "A"),
            Subject(3, 1, "과학", "생활과과학", 2, None, "A"),
        ])
    return rows


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_kmou_perfect_record600_practical400():
    result = calculate(_row(379), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "KMOU_2027_OFFICIAL_ARTSPORT_RECORD600_PRACTICAL400"
    assert result.record_score == 600.0
    assert result.record_full_score == 600.0
    assert result.practical_full_score == 400.0
    assert result.full_practical_total == 1000.0


def test_kmou_second_grade_matches_official_db_scale():
    result = calculate(_row(380), _subjects(2, include_career=False), {})
    assert result.status == "ready"
    assert result.reflected_average_grade == 2.0
    assert result.record_score == 585.0
    assert result.full_practical_total == 985.0


def test_kmou_custom_practical_score_is_used():
    result = calculate(_row(381), _subjects(), {"practical_score": 350})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.full_practical_total == 950.0


def test_kmou_school_violence_deducts_from_total():
    result = calculate(_row(382), _subjects(), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.record_score == 600.0
    assert result.full_practical_total == 930.0


def test_kmou_arts_sports_subject_flags_match_official_guide():
    for uid in KMOU_UIDS:
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        school_info = json.loads(row["school_info_json"])
        subject_flags = score_logic["subject_flags"]

        for subject in ("국어", "영어", "수학", "사회"):
            assert raw[f"{subject}반영"] == "O"
            assert subject_flags[subject] == "O"

        assert raw["기타과목반영"] == "X"
        assert subject_flags["기타"] == "X"
        assert raw["과학반영"] == ""
        assert subject_flags["과학"] == ""
        assert "국어, 영어, 수학, 사회(한국사 포함)" in score_logic["codex_subject_evidence"]
        assert row["pdf_rel_path"] == school_info["pdf_rel_path"]
        assert row["text_path"] == school_info["text_path"]
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert _sha256(row["pdf_rel_path"]) == OFFICIAL_PDF_SHA256
        assert _sha256(row["text_path"]) == OFFICIAL_TEXT_SHA256


if __name__ == "__main__":
    for test in [
        test_kmou_perfect_record600_practical400,
        test_kmou_second_grade_matches_official_db_scale,
        test_kmou_custom_practical_score_is_used,
        test_kmou_school_violence_deducts_from_total,
        test_kmou_arts_sports_subject_flags_match_official_guide,
    ]:
        test()
    print("kmou_formula_tests_ok")
