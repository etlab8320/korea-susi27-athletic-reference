from dataclasses import dataclass
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 8.0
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
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _subjects(rank_grade=1, credit=8.0):
    rows = []
    for group, count in [("국어", 3), ("영어", 3), ("수학", 3), ("사회", 2), ("과학", 2)]:
        for idx in range(count):
            rows.append(Subject(1 + (idx // 2), 1 + (idx % 2), group, f"{group}{idx}", credit, rank_grade=rank_grade))
    rows.extend([
        Subject(2, 1, "국어", "진로A", credit, rank_grade=None, achievement="A"),
        Subject(2, 1, "영어", "진로B", credit, rank_grade=None, achievement="A"),
        Subject(2, 1, "수학", "진로C", credit, rank_grade=None, achievement="A"),
    ])
    return rows


def test_hanbat_general_and_regional_use_same_official_formula():
    for uid in ("390", "392"):
        result = calculate(_row(uid), _subjects(), {})
        assert result.status == "ready"
        assert result.record_score == 545.0
        assert result.record_full_score == 545.0
        assert result.practical_full_score == 0.0
        assert result.full_practical_total == 545.0
        assert result.formula_key == "HANBAT_2027_BIGDATA_HEALTHCARE_RECORD545"


def test_hanbat_credit_weight_changes_official_maximum():
    result = calculate(_row("392"), _subjects(credit=2.0), {})
    assert result.status == "ready"
    assert result.record_score == 500.0
    assert result.record_full_score == 545.0


def test_hanbat_graduate_context_includes_grade3_semester2():
    subjects = [
        Subject(3, 1, "국어", "국어3-1", 8, rank_grade=9),
        Subject(3, 1, "영어", "영어3-1", 8, rank_grade=9),
        Subject(3, 1, "수학", "수학3-1", 8, rank_grade=9),
        Subject(3, 1, "사회", "사회3-1", 8, rank_grade=9),
        Subject(3, 2, "국어", "국어3-2", 8, rank_grade=1),
        Subject(3, 2, "영어", "영어3-2", 8, rank_grade=1),
        Subject(3, 2, "수학", "수학3-2", 8, rank_grade=1),
        Subject(3, 2, "과학", "과학3-2", 8, rank_grade=1),
    ]

    current = calculate(_row("392"), subjects, {})
    graduate = calculate(_row("392"), subjects, {"is_graduate": True})

    assert graduate.record_score > current.record_score
    assert any(item["subject"] == "국어3-2" for item in graduate.selected_subjects)


def test_hanbat_attendance_uses_unexcused_late_early_result_as_absence():
    result = calculate(
        _row("392"),
        _subjects(),
        {"unexcused_absence_days": 4, "unexcused_late": 2, "unexcused_early_leave": 1},
    )
    assert result.status == "ready"
    assert result.record_score == 540.0


def test_hanbat_school_violence_uses_highest_measure_deduction():
    result = calculate(_row("390"), _subjects(), {"school_violence_measures": [2, 8]})
    assert result.status == "ready"
    assert result.full_practical_total == 445.0


if __name__ == "__main__":
    for test in [
        test_hanbat_general_and_regional_use_same_official_formula,
        test_hanbat_credit_weight_changes_official_maximum,
        test_hanbat_graduate_context_includes_grade3_semester2,
        test_hanbat_attendance_uses_unexcused_late_early_result_as_absence,
        test_hanbat_school_violence_uses_highest_measure_deduction,
    ]:
        test()
    print("hanbat_formula_tests_ok")
