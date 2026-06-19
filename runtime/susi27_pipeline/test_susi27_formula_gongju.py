from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3

from susi27_university_formula_plugins import calculate


PDF_PATH = Path("source_files/pdfs_official/공주대학교/2027_공주대학교_수시모집요강.pdf")
OFFICIAL_PDF_SHA256 = "2b1418804004d65c23566d58915a49b9ad9f08c1e5b5f07ddab9562e08ef460e"
SPORT_SCIENCE_EVENTS = ["25m 왕복달리기", "제자리 멀리뛰기"]
PHYSICAL_ED_MINIMUM_CSAT = (
    "국어, 수학, 영어, 탐구(사회탐구, 과학탐구 과목 중 1개 과목) 영역 중 "
    "수학 포함하여 상위 2개 영역, 합산 7등급 이내 "
    "(단, 수학 과목 중 확률과 통계 과목 응시자는 합산 4등급 이내)"
)


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 3.0
    rank_grade: object = 1
    achievement: object = None


def _row(uid):
    with sqlite3.connect("susi27_staging.sqlite3") as con:
        con.row_factory = sqlite3.Row
        query = """
            select d.*, c.score_logic_json, c.attendance_logic_json,
                   c.practical_events_json, c.calculation_test_json,
                   c.eligibility_json, c.admission_meta_json
              from db_university_rows d
              left join susi_calculation_rules c using(university_id)
             where d.university_id=?
        """
        return dict(con.execute(query, (str(uid),)).fetchone())


def _json(row, key):
    return json.loads(row.get(key) or "{}")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subjects(rank_grade=1):
    subjects = [
        Subject(1, 1, "국어", "국어", rank_grade=rank_grade),
        Subject(1, 2, "수학", "수학", rank_grade=rank_grade),
        Subject(2, 1, "영어", "영어", rank_grade=rank_grade),
        Subject(2, 2, "사회", "사회", rank_grade=rank_grade),
        Subject(3, 1, "과학", "과학", rank_grade=rank_grade),
        Subject(3, 1, "한국사", "한국사", rank_grade=rank_grade),
        Subject(3, 1, "국어", "심화국어", 2, None, "A"),
    ]
    return subjects


def test_gongju_official_pdf_hash_is_locked():
    assert _sha256(PDF_PATH) == OFFICIAL_PDF_SHA256


def test_gongju_current_db_matches_official_practical_quota_and_minimum_csat():
    sport = _row(99)
    sport_raw = _json(sport, "raw_json")
    sport_practical = _json(sport, "practical_events_json")
    sport_score_logic = _json(sport, "score_logic_json")
    sport_meta = _json(sport, "admission_meta_json")
    sport_eligibility = _json(sport, "eligibility_json")
    assert sport_raw["실기1감점수"] == "10.5"
    assert sport_raw["수능최저"] == "X"
    assert sport_raw["최저기준"] == "없음"
    assert sport_practical["first_deduction"] == "10.5"
    assert [event["name"] for event in sport_practical["events"]] == SPORT_SCIENCE_EVENTS
    assert sport_score_logic["practical_events"] == SPORT_SCIENCE_EVENTS
    assert sport_score_logic["practical_deduction_per_step"] == 10.5
    assert sport_score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert sport_meta["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert sport_eligibility["has_minimum"] == "X"
    assert sport_eligibility["minimum_csat"] == "없음"

    rural = _row(100)
    rural_raw = _json(rural, "raw_json")
    rural_score_logic = _json(rural, "score_logic_json")
    rural_meta = _json(rural, "admission_meta_json")
    rural_eligibility = _json(rural, "eligibility_json")
    assert rural_raw["수능최저"] == "X"
    assert rural_raw["최저기준"] == "없음"
    assert rural_score_logic["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert rural_meta["minimum_csat"] == {"has_minimum": "X", "detail": "없음"}
    assert rural_eligibility["has_minimum"] == "X"
    assert rural_eligibility["minimum_csat"] == "없음"

    physical = _row(101)
    physical_raw = _json(physical, "raw_json")
    physical_score_logic = _json(physical, "score_logic_json")
    physical_eligibility = _json(physical, "eligibility_json")
    assert physical["quota"] == "10"
    assert physical_raw["정원"] == "10"
    assert physical_raw["최저기준"] == PHYSICAL_ED_MINIMUM_CSAT
    assert physical_score_logic["minimum_csat"]["detail"] == PHYSICAL_ED_MINIMUM_CSAT
    assert physical_eligibility["minimum_csat"] == PHYSICAL_ED_MINIMUM_CSAT


def test_gongju_sport_science_formula_smoke():
    result = calculate(_row(99), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "GONGJU_2027_SPORT_SCIENCE_GENERAL_RECORD30_PRACTICAL70"
    assert result.record_score == 301.5
    assert result.record_full_score == 301.5
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1001.5


def test_gongju_physical_education_formula_smoke():
    result = calculate(_row(101), _subjects(), {})
    assert result.status == "ready"
    assert result.formula_key == "GONGJU_2027_PHYSICAL_ED_GENERAL_RURAL_RECORD70_PRACTICAL30"
    assert result.record_score == 703.5
    assert result.record_full_score == 703.5
    assert result.practical_full_score == 300.0
    assert result.full_practical_total == 1003.5


def test_gongju_school_violence_is_total_score_deduction():
    result = calculate(_row(101), _subjects(), {"school_violence_measures": [2, 5]})
    assert result.status == "ready"
    assert result.record_score == 703.5
    assert result.full_practical_total == 933.5


if __name__ == "__main__":
    for test in [
        test_gongju_official_pdf_hash_is_locked,
        test_gongju_current_db_matches_official_practical_quota_and_minimum_csat,
        test_gongju_sport_science_formula_smoke,
        test_gongju_physical_education_formula_smoke,
        test_gongju_school_violence_is_total_score_deduction,
    ]:
        test()
    print("gongju_formula_tests_ok")
