from dataclasses import dataclass
import json
import sqlite3

from susi27_university_formula_plugins import calculate


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid: int) -> dict:
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json, c.admission_meta_json,
                   c.eligibility_json, c.practical_events_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row: dict, key: str) -> dict:
    return json.loads(row.get(key) or "{}")


def _full_subjects() -> list[Subject]:
    subjects: list[Subject] = []
    for category in ["국어", "영어", "수학", "사회"]:
        for index in range(4):
            subjects.append(Subject(1, 1, category, f"{category}{index + 1}", 3, 1))
    return subjects


def test_gwangju_formula_keys_and_minimum_csat_match_official_guide():
    expected = {
        102: ("GWANGJU_2027_PRACTICAL_COURSE270_ATT30_PRACTICAL700", {"has_minimum": "X", "detail": "없음"}),
        103: ("GWANGJU_2027_GENERAL_COURSE900_ATT100", {"has_minimum": "X", "detail": "없음"}),
    }
    for uid, (formula_key, minimum) in expected.items():
        row = _row(uid)
        raw = _json(row, "raw_json")
        score_logic = _json(row, "score_logic_json")
        meta = _json(row, "admission_meta_json")
        eligibility = _json(row, "eligibility_json")

        assert raw["수능최저"] == "X"
        assert raw["최저기준"] == "없음"
        assert score_logic["formula_key"] == formula_key
        assert score_logic["minimum_csat"] == minimum
        assert meta["minimum_csat"] == minimum
        assert eligibility["has_minimum"] == "X"
        assert eligibility["minimum_csat"] == "없음"


def test_gwangju_practical_formula_and_school_violence_deduction():
    result = calculate(_row(102), _full_subjects(), {"school_violence_measures": [4]})

    assert result.status == "ready"
    assert result.formula_key == "GWANGJU_2027_PRACTICAL_COURSE270_ATT30_PRACTICAL700"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 970.0


def test_gwangju_general_formula_and_school_violence_deduction():
    result = calculate(_row(103), _full_subjects(), {"school_violence_measures": [4]})

    assert result.status == "ready"
    assert result.formula_key == "GWANGJU_2027_GENERAL_COURSE900_ATT100"
    assert result.record_score == 1000.0
    assert result.record_full_score == 1000.0
    assert result.practical_full_score == 0.0
    assert result.full_practical_total == 900.0


def test_gwangju_no_attendance_record_uses_official_score():
    practical = calculate(_row(102), _full_subjects(), {"no_attendance_record": True})
    general = calculate(_row(103), _full_subjects(), {"no_attendance_record": True})

    assert practical.status == "ready"
    assert practical.record_score == 294.0
    assert practical.full_practical_total == 994.0
    assert general.status == "ready"
    assert general.record_score == 980.0
    assert general.full_practical_total == 980.0


def test_gwangju_foreign_high_school_counts_course_score_half_and_no_attendance_record():
    practical = calculate(_row(102), _full_subjects(), {"foreign_high_school": True})
    general = calculate(_row(103), _full_subjects(), {"foreign_high_school": True})

    assert practical.status == "ready"
    assert practical.record_score == 159.0
    assert practical.full_practical_total == 859.0
    assert general.status == "ready"
    assert general.record_score == 530.0
    assert general.full_practical_total == 530.0
