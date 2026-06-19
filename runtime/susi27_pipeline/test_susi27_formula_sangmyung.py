from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


SEOUL_OFFICIAL_PDF_SHA256 = "567027b54f092fb3683817005ae6f7df1e400231424c47a76c052c907449be01"
CHEONAN_OFFICIAL_PDF_SHA256 = "f433a0a0f05223bb8f206fbffd0150507899fa1b61934e51ee7b590cc895f4aa"
CHEONAN_OFFICIAL_TEXT = "/Users/etlab/.miho/discord/guilds/1507988396235296778/channels/10___1508422955460198420/threads/thread__1513557600497565696/work/susi27_pipeline/texts/pdfs_official__상명대학교__2027_상명대학교_천안캠퍼스_수시모집요강.txt"
CHEONAN_OFFICIAL_PDF = "source_files/pdfs_official/상명대학교/2027_상명대학교_천안캠퍼스_수시모집요강.pdf"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None
    course_type: str = "일반"


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.admission_meta_json,
               c.school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json_field(row, field):
    return json.loads(row[field])


def _subjects(rank_grade=1):
    categories = ["국어", "수학", "영어", "사회", "과학", "한국사", "기술가정"]
    rows = []
    for idx in range(14):
        rows.append(Subject(1 + idx // 6, 1 + idx % 2, categories[idx % len(categories)], f"일반{idx}", 3, rank_grade, None, "일반"))
    rows.append(Subject(3, 2, "국어", "졸업예정자 제외", 6, 9, None, "일반"))
    for i, achievement in enumerate(["A", "A", "A", "A"]):
        rows.append(Subject(3, 1, "사회", f"진로{i}", 2 + i, None, achievement, "진로"))
    return rows


def test_sangmyung_verify3_quota_and_source_locks():
    seoul = _row(222)
    cheonan = _row(217)
    seoul_raw = _json_field(seoul, "raw_json")
    seoul_meta = _json_field(seoul, "admission_meta_json")
    cheonan_raw = _json_field(cheonan, "raw_json")
    cheonan_meta = _json_field(cheonan, "admission_meta_json")
    cheonan_school_info = _json_field(cheonan, "school_info_json")

    assert seoul["quota"] == "7"
    assert seoul_raw["정원"] == "7"
    assert seoul_meta["quota"] == "7"
    assert hashlib.sha256(Path(seoul["pdf_rel_path"]).read_bytes()).hexdigest() == SEOUL_OFFICIAL_PDF_SHA256

    assert cheonan["quota"] == "37"
    assert cheonan_raw["정원"] == "37"
    assert cheonan_meta["quota"] == "37"
    assert cheonan["pdf_rel_path"] == "source_files/pdfs_official/상명대학교/2027_상명대학교_천안캠퍼스_수시모집요강.pdf"
    assert cheonan_school_info["pdf_rel_path"] == cheonan["pdf_rel_path"]
    assert cheonan_school_info["text_path"] == cheonan["text_path"]
    assert hashlib.sha256(Path(cheonan["pdf_rel_path"]).read_bytes()).hexdigest() == CHEONAN_OFFICIAL_PDF_SHA256

    for uid in (223, 224):
        row = _row(uid)
        school_info = _json_field(row, "school_info_json")
        assert row["pdf_rel_path"] == CHEONAN_OFFICIAL_PDF
        assert row["text_path"] == CHEONAN_OFFICIAL_TEXT
        assert school_info["pdf_rel_path"] == CHEONAN_OFFICIAL_PDF
        assert school_info["text_path"] == CHEONAN_OFFICIAL_TEXT
        assert hashlib.sha256(Path(row["pdf_rel_path"]).read_bytes()).hexdigest() == CHEONAN_OFFICIAL_PDF_SHA256


def test_sangmyung_seoul_sports_health_record300_practical700():
    result = calculate(_row(214), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "SMU_2027_OFFICIAL_SILGI_RECORD_PRACTICAL"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_sangmyung_cheonan_sports_convergence_record400_practical600():
    result = calculate(_row(217), _subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 400.0
    assert result.record_full_score == 400.0
    assert result.practical_full_score == 600.0
    assert result.full_practical_total == 1000.0


def test_sangmyung_grade3_semester2_excluded_for_expected_graduate_can_include():
    expected = calculate(_row(214), _subjects(), {})
    graduate = calculate(_row(214), _subjects(), {"is_graduate": True})
    assert expected.record_score == 300.0
    assert graduate.record_score < expected.record_score


def test_sangmyung_raw_practical_event_scores_scale_by_official_weights():
    result = calculate(_row(214), _subjects(), {"practical_event_scores": {"제자리 멀리뛰기": 100, "메디신볼 던지기": 95, "20m왕복달리기": 100}})
    assert result.full_practical_total == 989.5
    result = calculate(_row(217), _subjects(), {"practical_event_scores": {"50M 달리기": 100, "좌전굴": 95, "제자리 멀리뛰기": 100}})
    assert result.full_practical_total == 990.0


def test_sangmyung_school_violence_deduction_and_practical_absent():
    result = calculate(_row(217), _subjects(), {"school_violence_measure": 5})
    assert result.full_practical_total == 995.0
    result = calculate(_row(217), _subjects(), {"school_violence_measure": 6})
    assert result.full_practical_total == 995.0
    result = calculate(_row(217), _subjects(), {"school_violence_measure": 8})
    assert result.full_practical_total == 990.0
    result = calculate(_row(217), _subjects(), {"school_violence_measures": [5, 8]})
    assert result.full_practical_total == 990.0
    absent = calculate(_row(214), _subjects(), {"practical_absent": True})
    assert absent.status == "sangmyung_practical_absent_ineligible"
    assert absent.full_practical_total is None


def test_sangmyung_db_formula_keys_and_minimum_csat_are_normalized():
    expected_keys = {
        214: "SMU_2027_OFFICIAL_SILGI_RECORD_PRACTICAL",
        217: "SMU_2027_OFFICIAL_SILGI_RECORD_PRACTICAL",
        222: "SMU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION",
        223: "SMU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION",
        224: "SMU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION",
    }
    for uid, formula_key in expected_keys.items():
        row = _row(uid)
        raw = _json_field(row, "raw_json")
        score_logic = _json_field(row, "score_logic_json")
        admission_meta = _json_field(row, "admission_meta_json")
        assert score_logic["formula_key"] == formula_key
        assert raw["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert score_logic["minimum_csat"] == {"has_minimum": False, "detail": "없음"}
        assert admission_meta["minimum_csat"] == {"has_minimum": False, "detail": "없음"}


def test_sangmyung_student_comprehensive_tracks_are_non_calculation():
    for uid in (222, 223, 224):
        result = calculate(_row(uid), _subjects(), {})
        assert result.status == "non_calculation_track"
        assert result.formula_key == "SMU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


if __name__ == "__main__":
    for test in [
        test_sangmyung_verify3_quota_and_source_locks,
        test_sangmyung_seoul_sports_health_record300_practical700,
        test_sangmyung_cheonan_sports_convergence_record400_practical600,
        test_sangmyung_grade3_semester2_excluded_for_expected_graduate_can_include,
        test_sangmyung_raw_practical_event_scores_scale_by_official_weights,
        test_sangmyung_school_violence_deduction_and_practical_absent,
        test_sangmyung_db_formula_keys_and_minimum_csat_are_normalized,
        test_sangmyung_student_comprehensive_tracks_are_non_calculation,
    ]:
        test()
    print("sangmyung_formula_tests_ok")
