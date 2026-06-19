from dataclasses import dataclass
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 1.0
    rank_grade: object = 9
    achievement: object = None


def _row(uid: str = "157"):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json,
               c.admission_meta_json c_admission_meta_json,
               c.eligibility_json c_eligibility_json,
               c.school_info_json c_school_info_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (uid,)).fetchone())


def test_dongmyeong_current_student_excludes_grade3_semester2_but_graduate_includes_it():
    subjects = [
        Subject(1, 1, "국어", "국어1", rank_grade=9),
        Subject(2, 1, "영어", "영어1", rank_grade=9),
        Subject(3, 1, "수학", "수학1", rank_grade=9),
        Subject(3, 2, "국어", "졸업자3-2", rank_grade=1),
    ]

    current = calculate(_row(), subjects, {})
    graduate = calculate(_row(), subjects, {"is_graduate": True})

    assert current.record_score == 937.0
    assert graduate.record_score > current.record_score
    assert any(item["subject"] == "졸업자3-2" for item in graduate.selected_subjects)
