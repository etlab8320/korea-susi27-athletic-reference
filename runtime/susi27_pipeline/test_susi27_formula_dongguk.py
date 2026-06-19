import json
import sqlite3

import pytest

from susi27_university_formula_plugins import SubjectRecord, calculate


WISE_RECORD_KEY = "DGU_WISE_2027_ARTSPORT_KORENG_TOP6_CREDITWEIGHTED_NOCAREER_TO_3_1_RECORD1000"
WISE_PRACTICAL_KEY = "DGU_WISE_2027_PRACTICAL_KORENG_TOP6_CREDITWEIGHTED_NOCAREER_TO_3_1_RATIO300"
SEOUL_PE_KEY = "DGU_2027_PRACTICAL_TOP10_NOCREDIT_GRADE10BASE_TO_3_1_CAREER_RANKONLY"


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


def _wise_subjects():
    return [
        SubjectRecord(1, 1, "국어", "국어1", 4, 1, None),
        SubjectRecord(1, 2, "국어", "국어2", 4, 1, None),
        SubjectRecord(2, 1, "국어", "국어3", 4, 1, None),
        SubjectRecord(1, 1, "영어", "영어1", 4, 1, None),
        SubjectRecord(1, 2, "영어", "영어2", 4, 1, None),
        SubjectRecord(2, 1, "영어", "영어3", 4, 1, None),
        SubjectRecord(3, 2, "국어", "제외3-2", 4, 1, None),
        SubjectRecord(1, 1, "수학", "제외수학", 4, 1, None),
        SubjectRecord(1, 1, "영어", "제외진로", 4, None, "A"),
    ]


def _seoul_subjects():
    groups = ["국어", "수학", "사회", "과학", "영어", "한국사", "국어", "수학", "사회", "영어"]
    grades = [1, 2, 3, 4, 5, 6, 7, 8, 9, 1]
    credits = [1, 1, 1, 1, 1, 1, 1, 1, 10, 1]
    return [
        SubjectRecord(1 + index // 5, 1 + index % 2, groups[index], f"과목{index}", credits[index], grades[index], None)
        for index in range(10)
    ]


def test_dongguk_formula_keys_and_minimum_csat_are_normalized():
    expected = {
        "147": WISE_RECORD_KEY,
        "148": WISE_RECORD_KEY,
        "149": WISE_PRACTICAL_KEY,
        "151": WISE_RECORD_KEY,
        "152": WISE_RECORD_KEY,
        "153": WISE_PRACTICAL_KEY,
        "154": WISE_RECORD_KEY,
        "155": SEOUL_PE_KEY,
        "156": WISE_RECORD_KEY,
    }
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


def test_dongguk_wise_record_and_practical_tracks():
    record = calculate(_row("147"), _wise_subjects(), {})
    practical = calculate(_row("149"), _wise_subjects(), {})

    assert record.formula_key == WISE_RECORD_KEY
    assert record.record_score == pytest.approx(1000.0)
    assert record.record_full_score == pytest.approx(1000.0)
    assert practical.formula_key == WISE_PRACTICAL_KEY
    assert practical.record_score == pytest.approx(300.0)
    assert practical.practical_full_score == pytest.approx(700.0)
    assert practical.full_practical_total == pytest.approx(1000.0)


def test_dongguk_seoul_pe_uses_no_credit_average_for_top10():
    result = calculate(_row("155"), _seoul_subjects(), {"unexcused_absence_days": 7, "unexcused_late": 1, "unexcused_early_leave": 3})

    assert result.formula_key == SEOUL_PE_KEY
    assert result.record_score == pytest.approx(260.6)
    assert result.record_full_score == pytest.approx(300.0)
    assert result.practical_full_score == pytest.approx(700.0)
    assert result.full_practical_total == pytest.approx(960.6)


def test_dongguk_seoul_pe_converts_practical_event_scores_to_700_scale():
    result = calculate(_row("155"), _seoul_subjects(), {"practical_event_scores": [100, 100, 100, 100]})

    assert result.formula_key == SEOUL_PE_KEY
    assert result.record_score == pytest.approx(272.6)
    assert result.practical_full_score == pytest.approx(700.0)
    assert result.full_practical_total == pytest.approx(972.6)
