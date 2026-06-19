from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/가톨릭관동대학교/2027_가톨릭관동대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__가톨릭관동대학교__2027_가톨릭관동대학교_수시모집요강.txt")
FETCHED_PDF_PATH = Path("verify_27_audit/fetched_pdfs/가톨릭관동대학교.pdf")
FETCHED_TEXT_PATH = Path("verify_27_audit/fetched_pdfs/가톨릭관동대학교.txt")
OFFICIAL_PDF_SHA256 = "6c5e1b07a6cd1671e2e6145c91f88719abefd54603cf87842328c0664d70f1f6"
OFFICIAL_TEXT_SHA256 = "ac66b82800e69d433ac3642505da2a8529c071a8fee7149f9ed1ba4d1260956e"
OFFICIAL_FETCHED_TEXT_SHA256 = "b631970b34ff27a4aad3f1c7f7887d521003dbacca6d9afee4b765ee10c2b8dc"
SOURCE_ROWS = ["2", "3", "4"]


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
               c.school_info_json, c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _perfect_subjects():
    groups = ["국어", "영어", "수학", "사회", "과학", "한국사"] * 2
    return [
        Subject(1 if index < 6 else 2, 1, group, f"{group}{index}", 1, 1)
        for index, group in enumerate(groups)
    ]


def test_cku_official_source_and_quota_rows():
    active_text = TEXT_PATH.read_text()

    assert _sha256(FETCHED_PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(FETCHED_TEXT_PATH) == OFFICIAL_FETCHED_TEXT_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256
    assert "스포츠레저학전공                                 40" in active_text
    assert "스포츠재활의학전공                                47" in active_text

    leisure = _row(2)
    rehab = _row(3)
    assert leisure["department"] == "스포츠레저학전공"
    assert leisure["quota"] == "40"
    assert _json(leisure["raw_json"])["정원"] == "40"
    assert rehab["department"] == "스포츠재활의학전공"
    assert rehab["quota"] == "47"
    assert _json(rehab["raw_json"])["정원"] == "47"


def test_cku_top_level_official_source_hashes_are_synced():
    for uid in SOURCE_ROWS:
        row = _row(uid)
        score_logic = _json(row["score_logic_json"])
        school_info = _json(row["school_info_json"])
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert score_logic["official_fetched_text_sha256"] == OFFICIAL_FETCHED_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_fetched_text_sha256"] == OFFICIAL_FETCHED_TEXT_SHA256


def test_cku_sports_leisure_and_rehab_calculate_with_600_400_split():
    for uid in [2, 3]:
        row = _row(uid)
        result = calculate(row, _perfect_subjects(), {})
        score_logic = _json(row["score_logic_json"])
        attendance = _json(row["attendance_logic_json"])

        assert result.status == "ready"
        assert result.formula_key == "CKU_2027_TOP12_CAREER_MAX2_ABC_124_CREDIT_WEIGHTED_TO_3_1"
        assert result.record_score == 600.0
        assert result.record_full_score == 600.0
        assert result.practical_full_score == 400.0
        assert result.full_practical_total == 1000.0
        assert score_logic["stage_weights"]["stage2_record"] == "60"
        assert score_logic["stage_weights"]["stage2_practical"] == "40"
        assert attendance["calculation_status"] == "no_separate_attendance_component"


def test_cku_practical_events_are_department_specific():
    leisure = _json(_row(2)["practical_events_json"])
    rehab = _json(_row(3)["practical_events_json"])
    assert [event["name"] for event in leisure["events"]] == ["제자리멀리뛰기", "10m 왕복달리기", "좌전굴"]
    assert [event["name"] for event in rehab["events"]] == ["제자리멀리뛰기", "10m왕복달리기", "메디신볼던지기"]
    assert leisure["practical_full_score"] == "400"
    assert rehab["practical_full_score"] == "400"


if __name__ == "__main__":
    for test in [
        test_cku_official_source_and_quota_rows,
        test_cku_top_level_official_source_hashes_are_synced,
        test_cku_sports_leisure_and_rehab_calculate_with_600_400_split,
        test_cku_practical_events_are_department_specific,
    ]:
        test()
    print("cku_formula_tests_ok")
