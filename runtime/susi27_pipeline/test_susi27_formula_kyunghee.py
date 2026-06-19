from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/경희대학교/2027_경희대학교_수시모집요강.pdf")
TEXT_PATH = Path("texts/pdfs_official__경희대학교__2027_경희대학교_수시모집요강.txt")
OFFICIAL_PDF_SHA256 = "09bc3be36fc71c3eb3f88dc980b259118bf8753e2ebf76db375aea708e1f642e"
OFFICIAL_TEXT_SHA256 = "a9bb0cd1650640029c65aa24df17d18cf731763ecf90dab4ba97b7544078a514"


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
    with sqlite3.connect("susi27_staging.sqlite3") as con:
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


def _json(value):
    return json.loads(value or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _perfect_korean_english_subjects():
    return [
        Subject(1, 1, "국어", "국어1", 2, 1),
        Subject(1, 2, "국어", "국어2", 2, 1),
        Subject(2, 1, "영어", "영어1", 2, 1),
        Subject(2, 2, "영어", "영어2", 2, 1),
        Subject(3, 1, "국어", "진로국어", 1, None, "A"),
        Subject(3, 1, "영어", "진로영어", 1, None, "A"),
    ]


def test_kyunghee_official_pdf_hash_is_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256
    assert _sha256(TEXT_PATH) == OFFICIAL_TEXT_SHA256


def test_kyunghee_regional_official_rows_store_100_point_grade_table_and_formula():
    for uid in [63, 69]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        assert row["source_status"] == "official_pdf_codex_verified"
        assert raw["7등급점수"] == "23"
        assert score_logic["grade_points"] == {
            "1": 100,
            "2": 96,
            "3": 89,
            "4": 77,
            "5": 60,
            "6": 40,
            "7": 23,
            "8": 11,
            "9": 0,
        }
        assert score_logic["record_formula"] == {
            "course_component": "A * 5.6",
            "attendance_service_component": "B * 1.4",
            "other_component": "교과종합평가 300점은 정성평가",
            "record_full_score": 700,
            "total_full_score": 1000,
        }


def test_kyunghee_neorenaissance_current_quotas_match_official_rows():
    expected = {
        58: ("골프산업학과", "4"),
        72: ("태권도학과", "12"),
    }
    for uid, (department, quota) in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        assert row["department"] == department
        assert row["admission_track"] == "네오르네상스"
        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["quota"] == quota
        assert raw["정원"] == quota


def test_kyunghee_non_calculation_rows_stay_blocked():
    expected_minimum = {
        58: {"has_minimum": "X", "detail": "없음"},
        61: {"has_minimum": "X", "detail": "없음"},
        62: {"has_minimum": "O", "detail": "국,수,영,사/과(2과목) 중 1개 영역 이상 3등급 이내"},
        67: {"has_minimum": "X", "detail": "없음"},
        68: {"has_minimum": "O", "detail": "국,수,영,사/과(2과목) 중 1개 영역 이상 3등급 이내"},
        72: {"has_minimum": "X", "detail": "없음"},
    }
    for uid, minimum in expected_minimum.items():
        row = _row(uid)
        score_logic = _json(row["score_logic_json"])
        result = calculate(row, _perfect_korean_english_subjects(), {"service_hours": 15})

        assert score_logic["formula_key"] == "KHU_2027_NON_CALCULATION_TRACK"
        assert score_logic["minimum_csat"] == minimum
        assert result.status == "non_calculation_track"
        assert result.formula_key == "KHU_2027_NON_CALCULATION_TRACK"


def test_kyunghee_regional_not_in_guide_rows_are_blocked():
    for uid in [59, 64, 73]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        result = calculate(row, _perfect_korean_english_subjects(), {"service_hours": 15})

        assert row["source_status"] == "not_in_2027_official_guide"
        assert row["q_status"] == "non_calculation_track"
        assert raw["정원"] == "0"
        assert [raw[f"{grade}등급점수"] for grade in range(1, 10)] == [""] * 9
        assert score_logic["calculation_scope"] == "not_in_2027_official_guide"
        assert score_logic["grade_points"] == {}
        assert score_logic["formula_key"] == "KHU_2027_NOT_IN_OFFICIAL_GUIDE"
        assert score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
        assert result.status == "non_calculation_track"
        assert result.formula_key == "KHU_2027_NOT_IN_OFFICIAL_GUIDE"


def test_kyunghee_taekwondo_teacher_certification_matches_official_star():
    for uid in [70, 71, 72, 73]:
        row = _row(uid)
        raw = _json(row["raw_json"])
        meta = _json(row["admission_meta_json"])
        assert raw["교직이수"] == "O"
        assert meta["teacher_certification"] == "O"
        assert meta["teacher_certification_bool"] is True


def test_kyunghee_taekwondo_current_rows_match_official_guide():
    expected = {
        70: ("기회균형I", "2", "official_pdf_codex_verified"),
        71: ("기회균형II", "3", "official_pdf_codex_verified"),
        72: ("네오르네상스", "12", "official_pdf_codex_verified"),
        73: ("지역균형", "0", "not_in_2027_official_guide"),
    }
    for uid, (track, quota, status) in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        score_logic = _json(row["score_logic_json"])
        school_info = _json(row["school_info_json"])

        assert row["department"] == "태권도학과"
        assert row["admission_track"] == track
        assert row["quota"] == quota
        assert raw["정원"] == quota
        assert row["source_status"] == status
        assert score_logic["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert score_logic["official_text_sha256"] == OFFICIAL_TEXT_SHA256
        assert school_info["official_pdf_sha256"] == OFFICIAL_PDF_SHA256
        assert school_info["official_text_sha256"] == OFFICIAL_TEXT_SHA256


def test_kyunghee_regional_formula_scores_official_existing_rows_only():
    for uid in [63, 69]:
        result = calculate(
            _row(uid),
            _perfect_korean_english_subjects(),
            {"unexcused_absence_days": 0, "service_hours": 15},
        )
        assert result.status == "ready"
        assert result.record_score == 700.0
        assert result.record_full_score == 700.0
        assert result.practical_full_score == 300.0
        assert result.full_practical_total == 1000.0
        assert result.formula_key == "KHU_2027_ARTSPORT_REGIONAL_KOREAN_ENGLISH_ALL_CAREER_TOP3_COURSE560_ATTEND_SERVICE140_REVIEW300"
        score_logic = _json(_row(uid)["score_logic_json"])
        assert score_logic["formula_key"] == result.formula_key
        assert score_logic["minimum_csat"] == {"has_minimum": "O", "detail": "국,수,영,사/과(2과목) 중 1개 영역 이상 3등급 이내"}


def test_kyunghee_graduate_context_includes_grade3_semester2():
    subjects = [
        Subject(3, 1, "국어", "국어3-1", 1, 9),
        Subject(3, 1, "영어", "영어3-1", 1, 9),
        Subject(3, 2, "국어", "국어3-2", 1, 1),
        Subject(3, 2, "영어", "영어3-2", 1, 1),
    ]

    current = calculate(_row(63), subjects, {"service_hours": 15})
    graduate = calculate(_row(63), subjects, {"service_hours": 15, "is_graduate": True})

    assert current.record_score == 140.0
    assert graduate.record_score > current.record_score
    assert any(item["subject"] == "국어3-2" for item in graduate.selected_subjects)


def test_kyunghee_school_violence_measure_4_deducts_five_percent():
    result = calculate(
        _row(63),
        _perfect_korean_english_subjects(),
        {"unexcused_absence_days": 0, "service_hours": 15, "school_violence_measure": 4},
    )

    assert result.record_score == 700.0
    assert result.full_practical_total == 950.0
    assert result.selected_subjects[-1]["category"] == "학교폭력"
    assert result.selected_subjects[-1]["deduction_rate"] == 0.05


def test_kyunghee_school_violence_measure_3_deducts_one_percent():
    result = calculate(
        _row(63),
        _perfect_korean_english_subjects(),
        {"unexcused_absence_days": 0, "service_hours": 15, "school_violence_measure": 3},
    )

    assert result.full_practical_total == 990.0


if __name__ == "__main__":
    for test in [
        test_kyunghee_official_pdf_hash_is_locked,
        test_kyunghee_regional_official_rows_store_100_point_grade_table_and_formula,
        test_kyunghee_neorenaissance_current_quotas_match_official_rows,
        test_kyunghee_non_calculation_rows_stay_blocked,
        test_kyunghee_regional_not_in_guide_rows_are_blocked,
        test_kyunghee_taekwondo_teacher_certification_matches_official_star,
        test_kyunghee_taekwondo_current_rows_match_official_guide,
        test_kyunghee_regional_formula_scores_official_existing_rows_only,
        test_kyunghee_graduate_context_includes_grade3_semester2,
        test_kyunghee_school_violence_measure_4_deducts_five_percent,
        test_kyunghee_school_violence_measure_3_deducts_one_percent,
    ]:
        test()
    print("kyunghee_formula_tests_ok")
