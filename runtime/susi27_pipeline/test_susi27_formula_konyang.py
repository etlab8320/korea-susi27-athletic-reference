from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/건양대학교/2027_건양대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__건양대학교__2027_건양대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/건양대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/건양대학교.txt")
OFFICIAL_PDF_SHA256 = "c970eee0ecb2dddc40e3f26c6a440ca9c7fc2ecce6cb22b6211b4dde7668a773"
OFFICIAL_TEXT_SHA256 = "2473d226cd5a357b6515f7734f47c8642a1598bfe1f68402cbba84dffe9b6a36"
OFFICIAL_FETCHED_TEXT_SHA256 = "5aa5f0a782470c4593aad49fa1e24187b4ecddd8f7cd35ad6985baaafcb863b5"
SOURCE_ROWS = ["11", "12", "13", "14"]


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
        select d.*, c.admission_meta_json, c.score_logic_json,
               c.eligibility_json, c.school_info_json,
               c.normalization_status_json, c.practical_events_json
          from db_university_rows d
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects():
    return [
        Subject(1, 1, "국어", "국어1", 1, 1),
        Subject(1, 1, "수학", "수학1", 1, 1),
        Subject(1, 1, "영어", "영어1", 1, 1),
        Subject(1, 1, "사회", "사회1", 1, 1),
        Subject(1, 1, "과학", "과학1", 1, 1),
        Subject(1, 1, "기타", "기타1", 1, 1),
    ]


def _subjects_top_six():
    return [
        Subject(1, 1, "국어", "국어1", 1, 1),
        Subject(1, 1, "수학", "수학1", 1, 1),
        Subject(1, 1, "영어", "영어1", 1, 1),
        Subject(1, 1, "사회", "사회1", 1, 1),
        Subject(1, 1, "한국사", "한국사1", 1, 1),
        Subject(1, 1, "과학", "과학1", 1, 1),
        Subject(1, 1, "과학", "과학2", 1, 9),
    ]


def test_konyang_official_sources_are_locked():
    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_FETCHED_TEXT_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_konyang_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row, "score_logic_json")
        school_info = _json(row, "school_info_json")
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert score_logic["official_fetched_text_sha256"] == OFFICIAL_FETCHED_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_fetched_text_sha256"] == OFFICIAL_FETCHED_TEXT_SHA256


def test_konyang_rural_eligibility_exclusions_match_official_guide():
    row = _row(11)
    raw = _json(row, "raw_json")
    eligibility = _json(row, "eligibility_json")
    normalized = eligibility["normalized"]

    assert row["department"] == "스포츠의학전공"
    assert row["admission_track"] == "농어촌"
    assert row["quota"] == "2"
    assert raw["검정고시"] == "X"
    assert raw["체육고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "X"
    assert eligibility["special_purpose_high_school"] == "X"
    assert normalized["검정고시"] is False
    assert normalized["체육고"] is False
    assert normalized["특목고"] is False


def test_konyang_subject_flags_and_record_scores_match_current_official_contract():
    expected = {
        11: ("농어촌", "100", "0", "100.0", "KONYANG_2027_SPORTS_MEDICINE_RECORD100"),
        12: ("일반학생", "100", "0", "100.0", "KONYANG_2027_SPORTS_MEDICINE_RECORD100"),
        14: ("실기", "20", "80", "200.0", "KONYANG_2027_REHAB_PT_PRACTICAL_RECORD20_PRACTICAL80"),
    }
    for uid, (track, record_weight, practical_weight, grade1, formula_key) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        assert row["admission_track"] == track
        assert raw["기타과목반영"] == "X"
        assert raw["내신진로"] == "X"
        assert score_logic["subject_flags"]["기타"] == "X"
        assert score_logic["stage_weights"]["stage2_record"] == record_weight
        assert score_logic["stage_weights"]["stage2_practical"] == practical_weight
        assert score_logic["grade_points"]["1"] == grade1
        assert score_logic["formula_key"] == formula_key


def test_konyang_formula_outputs_and_noncalc_track_are_stable():
    general = calculate(_row(12), _subjects(), {})
    practical = calculate(_row(14), _subjects(), {})
    holistic = calculate(_row(13), _subjects(), {})

    assert general.status == "ready"
    assert general.record_score == 100.0
    assert general.record_full_score == 100.0
    assert general.full_practical_total == 100.0
    assert practical.status == "ready"
    assert practical.record_score == 200.0
    assert practical.record_full_score == 200.0
    assert practical.practical_full_score == 800.0
    assert practical.full_practical_total == 1000.0
    assert holistic.status == "non_calculation_track"
    assert holistic.record_score is None


def test_konyang_practical_score_input_respects_official_minimum_cutoff():
    failed = calculate(_row(14), _subjects(), {"practical_score": 320.3})
    passed = calculate(_row(14), _subjects(), {"practical_score": 320.4})

    assert failed.status == "konyang_practical_below_minimum_ineligible"
    assert failed.record_score == 200.0
    assert failed.practical_full_score == 320.3
    assert failed.full_practical_total == 520.3
    assert "실기 최저점 320.4점 미만" in failed.warnings[0]

    assert passed.status == "ready"
    assert passed.record_score == 200.0
    assert passed.practical_full_score == 320.4
    assert passed.full_practical_total == 520.4


def test_konyang_reflects_top_six_subjects_only():
    general = calculate(_row(12), _subjects_top_six(), {})
    practical = calculate(_row(14), _subjects_top_six(), {})

    assert len(general.selected_subjects) == 6
    assert general.record_score == 100.0
    assert practical.record_score == 200.0
