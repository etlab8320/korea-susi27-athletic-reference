import hashlib
import json
from pathlib import Path
from dataclasses import dataclass
import sqlite3

from susi27_university_formula_plugins import calculate

EXPECTED_PDF_SHA256 = "8388ee01a8607050b499141b70d86838753fc630c7f42afad8f53b97eaca3672"
EXPECTED_TEXT_SHA256 = "2f1c3cd7ee259018cb310f7a7fe8bd04a2a2098a8272fdbd29f617e6febf42a7"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _perfect_subjects():
    return [
        Subject(1, 1, "국어", "국어1", 2, 1),
        Subject(1, 1, "영어", "영어1", 2, 1),
        Subject(1, 1, "사회", "사회1", 2, 1),
        Subject(1, 1, "수학", "수학1", 2, 1),
        Subject(1, 1, "과학", "과학1", 2, 1),
        Subject(2, 1, "한국사", "한국사", 2, 1),
        Subject(2, 1, "국어", "진로국어", 2, None, "A"),
    ]


def _json(value):
    return json.loads(value)


def test_dankook_official_sources_are_locked():
    pdf = Path("source_files/pdfs_official/단국대학교/2027_단국대학교_수시모집요강.pdf")
    text = Path("texts/pdfs_official__단국대학교__2027_단국대학교_수시모집요강.txt")

    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXPECTED_PDF_SHA256
    assert hashlib.sha256(text.read_bytes()).hexdigest() == EXPECTED_TEXT_SHA256


def test_dankook_raw_components_keep_course_and_attendance_separate():
    expected = {
        115: {"2단계내신": "15", "2단계기타": "", "내신교과": "15", "내신출결": "5"},
        117: {"2단계내신": "95", "2단계기타": "5", "내신교과": "95", "내신출결": "5"},
        118: {"2단계내신": "65", "2단계기타": "5", "내신교과": "65", "내신출결": "5"},
        119: {"2단계내신": "95", "2단계기타": "5", "내신교과": "95", "내신출결": "5"},
    }
    for uid, components in expected.items():
        raw = _json(_row(uid)["raw_json"])
        assert {key: raw[key] for key in components} == components


def test_dankook_physical_education_practical_events_are_explicit():
    events = _json(_row(118)["practical_events_json"])["events"]
    assert events == [
        {"name": "왕복달리기(10m×4회)", "weight_percent": 25},
        {"name": "높이뛰기", "weight_percent": 25},
        {"name": "앉아윗몸앞으로굽히기", "weight_percent": 25},
        {"name": "배구스킬테스트(30초간 1회 측정)", "weight_percent": 25},
    ]


def test_dankook_practical_excellence_is_course150_attendance50_practical800():
    row = _row(115)
    raw = _json(row["raw_json"])
    logic = _json(row["score_logic_json"])
    meta = _json(row["admission_meta_json"])

    assert raw["minimum_csat"]["has_minimum"] is False
    assert logic["minimum_csat"]["has_minimum"] is False
    assert meta["minimum_csat"]["has_minimum"] is False

    result = calculate(row, _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.formula_key == "DANKOOK_2027_OFFICIAL_COURSE_ATTENDANCE_PRACTICAL"
    assert result.record_score == 200.0
    assert result.record_full_score == 200.0
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 1000.0


def test_dankook_graduate_includes_third_grade_second_semester():
    subjects = _perfect_subjects()
    subjects.append(Subject(3, 2, "국어", "졸업생3-2국어", 2, 9))

    current = calculate(_row(115), subjects, {"unexcused_absence_days": 0})
    graduate = calculate(_row(115), subjects, {"unexcused_absence_days": 0, "is_graduate": True})

    assert current.record_score == 200.0
    assert graduate.record_score == 175.0


def test_dankook_course_excellence_is_course950_attendance50():
    result = calculate(_row(117), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_dankook_exercise_prescription_course_excellence_is_course950_attendance50():
    result = calculate(_row(119), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.formula_key == "DANKOOK_2027_OFFICIAL_COURSE_ATTENDANCE_PRACTICAL"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 1000.0


def test_dankook_regional_physical_education_is_course650_attendance50_practical300():
    result = calculate(_row(118), _perfect_subjects(), {"unexcused_absence_days": 0})
    assert result.status == "ready"
    assert result.record_score == 700.0
    assert result.record_full_score == 700.0
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 1000.0


def test_dankook_attendance_is_separate_component():
    result = calculate(_row(115), _perfect_subjects(), {"unexcused_absence_days": 16})
    assert result.record_score == 190.0
    assert result.full_practical_total == 990.0


def test_dankook_practical_raw_score_scales_from_100():
    result = calculate(_row(115), _perfect_subjects(), {"practical_raw_score": 96})
    assert result.practical_full_score == 800.0
    assert result.full_practical_total == 968.0


def test_dankook_school_violence_deduction_for_non_regional():
    result = calculate(_row(115), _perfect_subjects(), {"school_violence_measure": 6})
    assert result.full_practical_total == 970.0


def test_dankook_regional_school_violence_measure_4_is_ineligible():
    result = calculate(_row(118), _perfect_subjects(), {"school_violence_measure": 4})
    assert result.status == "dankook_school_violence_ineligible"
    assert result.formula_key == "DANKOOK_2027_SCHOOL_VIOLENCE_INELIGIBLE"


if __name__ == "__main__":
    for test in [
        test_dankook_practical_excellence_is_course150_attendance50_practical800,
        test_dankook_course_excellence_is_course950_attendance50,
        test_dankook_exercise_prescription_course_excellence_is_course950_attendance50,
        test_dankook_regional_physical_education_is_course650_attendance50_practical300,
        test_dankook_attendance_is_separate_component,
        test_dankook_practical_raw_score_scales_from_100,
        test_dankook_school_violence_deduction_for_non_regional,
        test_dankook_regional_school_violence_measure_4_is_ineligible,
    ]:
        test()
    print("dankook_formula_tests_ok")
