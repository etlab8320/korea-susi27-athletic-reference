from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate

FORMULA_KEY = "BAEJAE_2027_COURSE_BEST10"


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
            select d.*, q.status q_status,
                   c.score_logic_json, c.eligibility_json,
                   c.admission_meta_json, c.department_rename_json
              from db_university_rows d
              left join rule_extraction_queue q using(university_id)
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _split_group_subjects(core_grade=1, second_grade=1, school_grade=1):
    rows = [
        Subject(school_grade, 1, "국어", "국어1", rank_grade=core_grade),
        Subject(school_grade, 1, "국어", "국어2", rank_grade=core_grade),
        Subject(school_grade, 1, "영어", "영어1", rank_grade=core_grade),
        Subject(school_grade, 1, "영어", "영어2", rank_grade=core_grade),
        Subject(school_grade, 1, "수학", "수학1", rank_grade=core_grade),
    ]
    rows.extend(
        [
            Subject(school_grade, 1, "사회", "사회1", rank_grade=second_grade),
            Subject(school_grade, 1, "사회", "사회2", rank_grade=second_grade),
            Subject(school_grade, 1, "과학", "과학1", rank_grade=second_grade),
            Subject(school_grade, 1, "한국사", "한국사", rank_grade=second_grade),
            Subject(school_grade, 1, "한문", "한문", rank_grade=second_grade),
        ]
    )
    return rows


def test_baejae_sports_health_rehab_current_quotas_match_official_pdf():
    expected = {
        195: ("교과", "15"),
        196: ("일반고교과", "10"),
        197: ("지역인재Ⅰ", "5"),
    }
    for uid, (track, quota) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        assert row["department"] == "스포츠지도건강재활"
        assert row["admission_track"] == track
        assert row["source_status"] == "official_pdf_codex_verified"
        assert row["quota"] == quota
        assert raw["정원"] == quota


def test_baejae_formula_keys_and_minimum_csat_are_normalized():
    for uid in (194, 195, 196, 197):
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        admission_meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert score_logic["formula_key"] == FORMULA_KEY
        assert raw["minimum_csat"]["has_minimum"] is False
        assert score_logic["minimum_csat"]["has_minimum"] is False
        assert admission_meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_baejae_general_high_school_track_allows_special_purpose_sports_high_school():
    row = _row(196)
    raw = _json(row, "raw_json")
    eligibility = _json(row, "eligibility_json")
    normalized = eligibility["normalized"]

    assert raw["검정고시"] == "X"
    assert raw["일반고"] == "O"
    assert raw["체육고"] == "O"
    assert raw["특성화고"] == "X"
    assert eligibility["qualification_exam"] == "X"
    assert eligibility["sports_high_school"] == "O"
    assert eligibility["special_purpose_high_school"] == "O"
    assert normalized["검정고시"] is False
    assert normalized["체육고"] is True
    assert normalized["특목고"] is True
    assert normalized["특성화고"] is False


def test_baejae_record_forces_five_subjects_from_each_official_group():
    subjects = [
        Subject(1, 1, "국어", f"국어{index}", rank_grade=1)
        for index in range(10)
    ]
    subjects.extend(
        Subject(1, 1, "사회", f"사회{index}", rank_grade=9)
        for index in range(5)
    )

    result = calculate(_row(195), subjects, {})

    assert result.status == "ready"
    assert result.record_score == 800.0
    assert len([row for row in result.selected_subjects if row["category"] in {"국어", "영어", "수학"}]) == 5
    assert len([row for row in result.selected_subjects if row["category"] in {"사회", "과학", "한국사", "기타"}]) == 5


def test_baejae_record_applies_second_grade_subject_bonus():
    first_grade = calculate(_row(195), _split_group_subjects(core_grade=2, second_grade=2, school_grade=1), {})
    second_grade = calculate(_row(195), _split_group_subjects(core_grade=2, second_grade=2, school_grade=2), {})

    assert first_grade.record_score == 970.0
    assert second_grade.record_score == 990.0


if __name__ == "__main__":
    test_baejae_sports_health_rehab_current_quotas_match_official_pdf()
    test_baejae_general_high_school_track_allows_special_purpose_sports_high_school()
    test_baejae_record_forces_five_subjects_from_each_official_group()
    test_baejae_record_applies_second_grade_subject_bonus()
    print("baejae_formula_tests_ok")
