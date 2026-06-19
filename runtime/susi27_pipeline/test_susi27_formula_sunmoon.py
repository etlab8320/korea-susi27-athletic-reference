from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "881a0f399eb8f40bcc7f7dd1f60480495eac42a2ac10979eff85f68198ab3955"
OFFICIAL_TEXT_SHA256 = "c6e391053cbbc22378a52fa696e33cdb61e2382bdfd49d664a9e65e0b4deb917"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid=246):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.admission_meta_json,
               c.eligibility_json,
               c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _rank_subjects(grades):
    groups = ["국어", "영어", "수학", "사회", "과학", "한국사"]
    terms = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)]
    return [
        Subject(terms[idx % len(terms)][0], terms[idx % len(terms)][1], groups[idx % len(groups)], f"과목{idx}", 1, rank)
        for idx, rank in enumerate(grades)
    ]


def test_sunmoon_active_sources_match_official_fetch():
    active_pdf = Path("source_files/pdfs_official/선문대학교/2027_선문대학교_수시모집요강.pdf")
    fetched_pdf = Path("verify_27_audit/fetched_pdfs/선문대학교.pdf")
    active_text = Path("texts/pdfs_official__선문대학교__2027_선문대학교_수시모집요강.txt")
    fetched_text = Path("verify_27_audit/fetched_pdfs/선문대학교.txt")
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == OFFICIAL_PDF_SHA256
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == OFFICIAL_TEXT_SHA256
    assert hashlib.sha256(active_pdf.read_bytes()).hexdigest() == hashlib.sha256(fetched_pdf.read_bytes()).hexdigest()
    assert hashlib.sha256(active_text.read_bytes()).hexdigest() == hashlib.sha256(fetched_text.read_bytes()).hexdigest()


def test_sunmoon_perfect_without_career_uses_twelve_subject_average():
    result = calculate(_row(), _rank_subjects([1] * 12), {})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0


def test_sunmoon_official_example_average_8_1():
    ranks = [1, 1, 1, 2, 3, 3, 4, 4, 4, 4, 5, 5]
    rows = _rank_subjects(ranks)
    rows.extend([
        Subject(2, 1, "체육", "스포츠생활", 1, None, "A"),
        Subject(2, 2, "예술", "음악감상과 비평", 1, None, "A"),
        Subject(3, 1, "영어", "심화영어I", 1, None, "B"),
    ])
    result = calculate(_row(247), rows, {})
    assert result.status == "ready"
    assert result.record_score == 162.0
    assert result.full_practical_total == 962.0


def test_sunmoon_missing_rank_subjects_fill_grade_nine():
    result = calculate(_row(), _rank_subjects([1] * 10), {})
    assert result.status == "ready"
    assert result.record_score == 173.34
    assert result.full_practical_total == 973.34


def test_sunmoon_school_violence_uses_highest_deduction_only():
    result = calculate(_row(), _rank_subjects([1] * 12), {"school_violence_measures": [2, 5]})
    assert result.status == "ready"
    assert result.record_score == 200.0
    assert result.full_practical_total == 932.0
    assert {"category": "학교폭력", "subject": "조치사항 최고 감점", "point": -68.0} in result.selected_subjects


def test_sunmoon_current_db_matches_official_metadata_for_both_departments():
    expected = {
        246: ("스포츠과학과", "28"),
        247: ("피트니스재활학과", "27"),
    }
    grade_points = {
        "1": "200.0",
        "2": "180.0",
        "3": "160.0",
        "4": "140.0",
        "5": "120.0",
        "6": "100.0",
        "7": "80.0",
        "8": "60.0",
        "9": "40.0",
    }
    for uid, (department, quota) in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])
        score_logic = _json(row["score_logic_json"])
        school_info = _json(row["school_info_json"])
        practical = _json(row["practical_events_json"])
        calc_test = _json(row["calculation_test_json"])
        assert row["department"] == department
        assert raw["학과명"] == department
        assert raw["정원"] == quota
        assert meta["quota"] == quota
        assert school_info["department_current"] == department
        assert school_info["department_rename"]["current_name"] == department
        assert school_info["department_rename"]["previous_name"] != department
        assert school_info["pdf_rel_path"] == row["pdf_rel_path"]
        assert school_info["text_path"] == row["text_path"]
        assert raw["2단계내신"] == "20"
        assert raw["2단계실기"] == "80"
        assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [
            "200.0",
            "180.0",
            "160.0",
            "140.0",
            "120.0",
            "100.0",
            "80.0",
            "60.0",
            "40.0",
        ]
        assert score_logic["grade_points"] == grade_points
        assert score_logic["stage_weights"]["stage2_record"] == "20"
        assert score_logic["stage_weights"]["stage2_practical"] == "80"
        assert [event["name"] for event in practical["events"]] == ["20m왕복달리기", "메디신볼 던지기", "제자리멀리뛰기"]
        assert practical["practical_full_score"] == "800"
        assert practical["first_deduction"] == "8"
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert eligibility["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["formula_key"] == "SUNMOON_2027_PRACTICAL_RECORD200_PRACTICAL800"
        assert score_logic["career_conversion"] == {"A": 9.5, "B": 7.5, "C": 5.5, "D": 3.5, "E": 1.5}
        assert score_logic["school_violence_deductions"] == {
            "1": 17,
            "2": 17,
            "3": 34,
            "4": 34,
            "5": 68,
            "6": 68,
            "7": 68,
            "8": 136,
            "9": 136,
        }
        assert calc_test["status"] == "passed"
        assert calc_test["plugin_formula_key"] == "SUNMOON_2027_PRACTICAL_RECORD200_PRACTICAL800"


if __name__ == "__main__":
    for test in [
        test_sunmoon_active_sources_match_official_fetch,
        test_sunmoon_perfect_without_career_uses_twelve_subject_average,
        test_sunmoon_official_example_average_8_1,
        test_sunmoon_missing_rank_subjects_fill_grade_nine,
        test_sunmoon_school_violence_uses_highest_deduction_only,
        test_sunmoon_current_db_matches_official_metadata_for_both_departments,
    ]:
        test()
    print("sunmoon_formula_tests_ok")
