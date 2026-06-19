import json
import sqlite3

import pytest

from susi27_university_formula_plugins import SubjectRecord, calculate


FORMULA_KEY = "DAEJIN_2027_OFFICIAL_TOP18_RECORD_ONLY_OR_RECORD200_PRACTICAL800"
NO_RECRUITMENT_KEY = "DAEJIN_2027_NO_RECRUITMENT_ROW"


def _row(uid):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.normalization_status_json, c.school_info_json,
               c.admission_meta_json, c.eligibility_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _json(value):
    return json.loads(value)


def _subjects():
    subjects = []
    groups = ["국어", "영어", "수학", "사회", "한국사", "과학"]
    for index in range(18):
        subjects.append(SubjectRecord(1 + index // 8, 1 + index % 2, groups[index % len(groups)], f"과목{index}", 3, 1, None))
    subjects.append(SubjectRecord(3, 2, "국어", "제외3-2", 3, 1, None))
    return subjects


def _career_subjects_out_of_order():
    subjects = []
    groups = ["국어", "영어", "수학", "사회", "한국사", "과학"]
    for index in range(10):
        subjects.append(SubjectRecord(2, 1, "국어", f"진로C{index}", 1, None, "C"))
    for index in range(8):
        subjects.append(SubjectRecord(2, 2, "영어", f"진로A{index}", 1, None, "A"))
    for index in range(10):
        subjects.append(SubjectRecord(1 + index // 6, 1 + index % 2, groups[index % len(groups)], f"일반{index}", 1, 1, None))
    return subjects


def test_daejin_formula_keys_and_minimum_csat_are_normalized():
    expected = {"145": FORMULA_KEY, "146": FORMULA_KEY, "150": NO_RECRUITMENT_KEY}
    for uid, formula_key in expected.items():
        row = _row(uid)
        raw = _json(row["raw_json"])
        logic = _json(row["score_logic_json"])
        meta = _json(row["admission_meta_json"])
        eligibility = _json(row["eligibility_json"])

        assert logic["formula_key"] == formula_key
        assert raw["minimum_csat"]["has_minimum"] is False
        assert logic["minimum_csat"]["has_minimum"] is False
        assert meta["minimum_csat"]["has_minimum"] is False
        assert eligibility["minimum_csat"]["has_minimum"] is False


def test_daejin_basic_livelihood_track_uses_record1000_scale():
    result = calculate(_row("145"), _subjects(), {})

    assert result.status == "ready"
    assert result.formula_key == FORMULA_KEY
    assert result.record_score == pytest.approx(1000.0)
    assert result.record_full_score == pytest.approx(1000.0)
    assert result.practical_full_score == pytest.approx(0.0)
    assert len([item for item in result.selected_subjects if item.get("source") != "official_missing_subject_grade9"]) >= 18


def test_daejin_practical_track_uses_record200_practical800_scale():
    result = calculate(_row("146"), _subjects(), {})

    assert result.status == "ready"
    assert result.formula_key == FORMULA_KEY
    assert result.record_score == pytest.approx(200.0)
    assert result.record_full_score == pytest.approx(200.0)
    assert result.practical_full_score == pytest.approx(800.0)
    assert result.full_practical_total == pytest.approx(1000.0)


def test_daejin_selects_best_career_subjects_before_cap():
    result = calculate(_row("146"), _career_subjects_out_of_order(), {})

    assert result.status == "ready"
    assert result.record_score == pytest.approx(200.0)
    assert result.reflected_average_grade == pytest.approx(1.0)
    assert len([item for item in result.selected_subjects if item.get("source") == "career_achievement"]) == 8


def test_daejin_rural_zero_quota_row_is_not_calculated():
    result = calculate(_row("150"), _subjects(), {})

    assert result.status == "non_calculation_track"
    assert result.formula_key == NO_RECRUITMENT_KEY
    assert result.record_score is None
