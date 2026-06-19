from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/중부대학교/2027_중부대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__중부대학교__2027_중부대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/중부대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/중부대학교.txt")
OFFICIAL_PDF_SHA256 = "5e17fa43b088d4715510da510fa9c3a244949b7b83654b409f52ac04e427bc74"
OFFICIAL_TEXT_SHA256 = "62c7bf896928e996bbecdf1c73b1dad2f910d99b3507ee6aca9740ed0f6e32f6"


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
               c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1):
    groups = ["국어", "영어", "수학", "사회", "한국사", "과학"]
    return [
        Subject(1 + index // 8, 1 if index % 2 == 0 else 2, groups[index % len(groups)], f"과목{index}", 1, rank_grade)
        for index in range(12)
    ]


def _json(value):
    return json.loads(value)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_jungbu_official_source_hashes_are_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_TEXT_SHA256
    for uid in [334, 335, 336, 358, 359, 360]:
        row = _row(uid)
        score_logic = _json(row["score_logic_json"])
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_jungbu_current_db_values_match_official_mismatch_rows():
    expected = {
        334: ("9", "20", "80", "200.0", "195.0", "X", "800", "25.625"),
        335: ("8", "20", "80", "200.0", "195.0", "X", "800", "25.625"),
        336: ("18", "20", "80", "200.0", "195.0", "X", "800", "17.1"),
        358: ("3", "100", "", "1000.0", "980.0", "X", "", ""),
        359: ("3", "100", "", "1000.0", "980.0", "X", "", ""),
        360: ("1이내", "100", "", "1000.0", "980.0", "X", "", ""),
    }
    for uid, values in expected.items():
        raw = _json(_row(uid)["raw_json"])
        assert (
            raw["정원"],
            raw["2단계내신"],
            raw["2단계실기"],
            raw["1등급점수"],
            raw["2등급점수"],
            raw["기타과목반영"],
            raw["실기만점"],
            raw["실기1감점수"],
        ) == values


def test_jungbu_practical_excellence_is_record200_practical800():
    result = calculate(_row(334), _subjects(1), {})
    assert result.status == "ready"
    assert result.formula_key == "JUNGBU_2027_PRACTICAL_RECORD20_PRACTICAL80"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0


def test_jungbu_practical_grade2_record_is_195():
    result = calculate(_row(335), _subjects(2), {})
    assert result.status == "ready"
    assert result.record_score == 195.0
    assert result.full_practical_total == 995.0


def test_jungbu_special_pe_practical_metadata_matches_official_events():
    practical = _json(_row(336)["practical_events_json"])
    assert practical["no_practical"] is False
    assert practical["practical_full_score"] == "800"
    assert practical["first_deduction"] == "17.1"
    assert [event["name"] for event in practical["events"]] == ["10m왕복달리기", "제자리 멀리뛰기", "윗몸일으키기"]

    result = calculate(_row(336), _subjects(3), {"practical_score": 783})
    assert result.formula_key == "JUNGBU_2027_PRACTICAL_RECORD20_PRACTICAL80"
    assert result.record_score == 185.0
    assert result.practical_full_score == 783.0
    assert result.full_practical_total == 968.0


def test_jungbu_student_record_excellence_is_record1000():
    result = calculate(_row(358), _subjects(1), {})
    assert result.status == "ready"
    assert result.formula_key == "JUNGBU_2027_RECORD100"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_jungbu_student_record_grade4_8_band_is_700():
    result = calculate(_row(359), _subjects(4.8), {})
    assert result.status == "ready"
    assert result.record_score == 700.0
    assert result.full_practical_total == 700.0


def test_jungbu_record100_mixed_grades_use_final_average_band_table():
    subjects = [
        Subject(1, 1, "국어", "국어1", rank_grade=2),
        Subject(1, 1, "영어", "영어1", rank_grade=2),
        Subject(1, 2, "수학", "수학1", rank_grade=2),
        Subject(1, 2, "사회", "사회1", rank_grade=2),
        Subject(2, 1, "과학", "과학1", rank_grade=2),
        Subject(2, 1, "국어", "국어2", rank_grade=3),
        Subject(2, 2, "영어", "영어2", rank_grade=3),
        Subject(2, 2, "수학", "수학2", rank_grade=3),
        Subject(3, 1, "사회", "사회2", rank_grade=3),
        Subject(3, 1, "과학", "과학2", rank_grade=3),
    ]

    result = calculate(_row(358), subjects, {})

    assert result.status == "ready"
    assert result.reflected_average_grade == 2.5
    assert result.record_score == 940.0
    assert result.full_practical_total == 940.0


def test_jungbu_rural_eligibility_blocks_exam_and_sports_high_school():
    row = _row(360)
    raw = _json(row["raw_json"])
    eligibility = _json(row["eligibility_json"])
    assert row["quota"] == "1이내"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["normalized"]["검정고시"] is False
    assert eligibility["normalized"]["체육고"] is False


def test_jungbu_school_violence_deducts_from_total_score():
    result = calculate(_row(334), _subjects(1), {"school_violence_measure": 8})
    assert result.status == "ready"
    assert result.full_practical_total == 800.0


if __name__ == "__main__":
    for test in [
        test_jungbu_practical_excellence_is_record200_practical800,
        test_jungbu_official_source_hashes_are_locked,
        test_jungbu_current_db_values_match_official_mismatch_rows,
        test_jungbu_practical_grade2_record_is_195,
        test_jungbu_special_pe_practical_metadata_matches_official_events,
        test_jungbu_student_record_excellence_is_record1000,
        test_jungbu_student_record_grade4_8_band_is_700,
        test_jungbu_record100_mixed_grades_use_final_average_band_table,
        test_jungbu_rural_eligibility_blocks_exam_and_sports_high_school,
        test_jungbu_school_violence_deducts_from_total_score,
    ]:
        test()
    print("jungbu_formula_tests_ok")
