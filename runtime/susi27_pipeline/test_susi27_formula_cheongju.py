from dataclasses import dataclass
import hashlib
import json
import sqlite3

from susi27_university_formula_plugins import calculate


OFFICIAL_PDF_SHA256 = "0087d6b8031b9487dea75a151fc2b1e0543fb7717cbb56fb44434ed2f20497e0"
OFFICIAL_TEXT_SHA256 = "67d4de2387e4e6605443de7e3d92dd7c83462af3a1087eea17f5a883fa82db3c"


@dataclass
class Subject:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float = 2.0
    rank_grade: object = 1
    achievement: object = None
    raw_score: object = 100.0
    mean_score: object = 75.0
    standard_deviation: object = 12.0
    rank_percentile: object = None


def _row(uid=338):
    con = sqlite3.connect("susi27_staging.sqlite3")
    con.row_factory = sqlite3.Row
    query = """
        select d.*, q.status q_status, q.reason q_reason,
               c.score_logic_json, c.attendance_logic_json,
               c.practical_events_json, c.calculation_test_json,
               c.admission_meta_json, c.eligibility_json,
               c.normalization_status_json
          from db_university_rows d
          left join rule_extraction_queue q using(university_id)
          left join susi_calculation_rules c using(university_id)
         where d.university_id=?
    """
    return dict(con.execute(query, (str(uid),)).fetchone())


def _standard_subjects():
    groups = ["국어", "국어", "영어", "영어", "수학", "수학", "사회", "과학"]
    return [Subject(1 + index // 4, 1 + index % 2, group, f"과목{index}") for index, group in enumerate(groups)]


def _standard_subjects_with_point(raw_score=100.0):
    rows = _standard_subjects()
    for row in rows:
        row.raw_score = raw_score
    return rows


def _career_subject(group="과학", achievement="A"):
    return Subject(
        2,
        1,
        group,
        "진로선택A",
        credit=2.0,
        rank_grade=None,
        achievement=achievement,
        raw_score=None,
        mean_score=None,
        standard_deviation=None,
        rank_percentile=None,
    )


def _percentile_subjects(percentile=0.0):
    rows = _standard_subjects()
    for row in rows:
        row.raw_score = None
        row.mean_score = None
        row.standard_deviation = None
        row.rank_percentile = percentile
    return rows


def _achievement_subjects(achievement="수"):
    rows = _standard_subjects()
    for row in rows:
        row.raw_score = None
        row.mean_score = None
        row.standard_deviation = None
        row.rank_percentile = None
        row.achievement = achievement
    return rows


def test_cheongju_art_sports_standard_score_full_practical():
    result = calculate(_row(338), _standard_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_cheongju_official_source_and_verify3_contract():
    with open("source_files/pdfs_official/청주대학교/2027_청주대학교_수시모집요강.pdf", "rb") as pdf_file:
        assert hashlib.sha256(pdf_file.read()).hexdigest() == OFFICIAL_PDF_SHA256
    with open("texts/pdfs_official__청주대학교__2027_청주대학교_수시모집요강.txt", "rb") as text_file:
        assert hashlib.sha256(text_file.read()).hexdigest() == OFFICIAL_TEXT_SHA256

    art_sports = _row(338)
    art_raw = json.loads(art_sports["raw_json"])
    art_meta = json.loads(art_sports["admission_meta_json"])
    art_practical = json.loads(art_sports["practical_events_json"])
    assert art_sports["quota"] == "26"
    assert art_raw["정원"] == "26"
    assert art_raw["2단계내신"] == "30"
    assert art_raw["2단계실기"] == "70"
    assert art_raw["내신진로"] == "X"
    assert art_raw["실기만점"] == "700"
    assert art_raw["실기1감점수"] == "175"
    assert art_meta["quota"] == "26"
    assert art_meta["stage2"]["student_record"] == "30"
    assert art_meta["stage2"]["practical"] == "70"
    assert art_practical["practical_full_score"] == "700"

    athlete = _row(366)
    athlete_raw = json.loads(athlete["raw_json"])
    athlete_meta = json.loads(athlete["admission_meta_json"])
    assert athlete["quota"] == "15"
    assert athlete_raw["정원"] == "15"
    assert athlete_raw["내신진로"] == "X"
    assert athlete_meta["quota"] == "15"

    general = _row(367)
    general_raw = json.loads(general["raw_json"])
    assert general["quota"] == "21"
    assert general_raw["정원"] == "21"

    regional = _row(368)
    regional_raw = json.loads(regional["raw_json"])
    regional_eligibility = json.loads(regional["eligibility_json"])
    assert regional_raw["검정고시"] == "X"
    assert regional_eligibility["qualification_exam"] == "X"
    assert regional_eligibility["normalized"]["검정고시"] is False

    interview = _row(369)
    interview_raw = json.loads(interview["raw_json"])
    interview_eligibility = json.loads(interview["eligibility_json"])
    assert interview["admission_track"] == "교과면접전형"
    assert interview["quota"] == "5"
    assert interview_raw["전형명"] == "교과면접전형"
    assert interview_raw["정원"] == "5"
    assert interview_raw["검정고시"] == "X"
    assert interview_eligibility["qualification_exam"] == "X"
    assert interview_eligibility["normalized"]["검정고시"] is False


def test_cheongju_art_sports_pass_event_score():
    result = calculate(_row(338), _standard_subjects(), {"pass_events": 3})
    assert result.status == "ready"
    assert result.full_practical_total == 825.0


def test_cheongju_art_sports_absent_and_school_violence_rules():
    absent = calculate(_row(338), _standard_subjects(), {"practical_absent": True})
    deducted = calculate(_row(338), _standard_subjects(), {"school_violence_measures": [1, 6]})
    same_date = calculate(
        _row(338),
        _standard_subjects(),
        {"school_violence_incidents": [{"date": "2026-01-01", "measure": 1}, {"date": "2026-01-01", "measure": 4}]},
    )
    ineligible = calculate(_row(338), _standard_subjects(), {"school_violence_measure": 8})

    assert absent.status == "cheongju_practical_absent_ineligible"
    assert absent.full_practical_total is None
    assert deducted.status == "ready"
    assert deducted.full_practical_total == 850.0
    assert same_date.status == "ready"
    assert same_date.full_practical_total == 940.0
    assert ineligible.status == "cheongju_school_violence_ineligible"
    assert ineligible.full_practical_total is None


def test_cheongju_athlete_splits_course_attendance_interview_award():
    result = calculate(_row(366), _standard_subjects(), {})
    assert result.status == "ready"
    assert result.record_score == 300.0
    assert result.record_full_score == 300.0
    assert result.practical_full_score == 700.0
    assert result.full_practical_total == 1000.0


def test_cheongju_athlete_attendance_band():
    result = calculate(_row(366), _standard_subjects(), {"unexcused_absence_days": 7})
    assert result.status == "ready"
    assert result.record_score == 290.0
    assert result.full_practical_total == 990.0


def test_cheongju_record_only_and_interview_tracks():
    assert calculate(_row(367), _standard_subjects(), {}).full_practical_total == 1000.0
    assert calculate(_row(450), _standard_subjects(), {}).full_practical_total == 1000.0
    assert calculate(_row(451), _standard_subjects(), {}).full_practical_total == 1000.0
    assert calculate(_row(368), _standard_subjects(), {}).full_practical_total == 1000.0
    interview = calculate(_row(369), _standard_subjects(), {})
    assert interview.record_score == 700.0
    assert interview.practical_full_score == 300.0
    assert interview.full_practical_total == 1000.0


def test_cheongju_sports_rehab_missing_course_rows_are_registered_from_official_pdf():
    expected = {
        450: ("교과인재전형", "9"),
        451: ("미래인재전형", "6"),
    }
    for uid, (track, quota) in expected.items():
        row = _row(uid)
        raw = json.loads(row["raw_json"])
        score_logic = json.loads(row["score_logic_json"])
        admission = json.loads(row["admission_meta_json"])

        assert row["department"] == "스포츠재활학과"
        assert row["admission_track"] == track
        assert row["quota"] == quota
        assert raw["전형명"] == track
        assert raw["정원"] == quota
        assert score_logic["formula_key"] == "CHEONGJU_2027_RECORD1000"
        assert admission["quota"] == quota


def test_cheongju_sports_rehab_adds_career_a_bonus_inside_total_cap():
    subjects = _standard_subjects_with_point(98.0) + [_career_subject()]
    result = calculate(_row(367), subjects, {})

    assert result.status == "ready"
    assert result.record_score == 982.0
    assert result.full_practical_total == 982.0
    assert any(item["subject"] == "진로선택 A 가산점" and item["point"] == 2.0 for item in result.selected_subjects)


def test_cheongju_career_a_bonus_does_not_apply_to_life_pe_or_non_a():
    life_pe = calculate(_row(338), _standard_subjects_with_point(98.0) + [_career_subject()], {})
    non_a = calculate(_row(367), _standard_subjects_with_point(98.0) + [_career_subject(achievement="B")], {})

    assert life_pe.record_score == 294.0
    assert life_pe.full_practical_total == 994.0
    assert non_a.record_score == 980.0
    assert non_a.full_practical_total == 980.0


def test_cheongju_percentile_and_achievement_supported_inputs():
    percentile = calculate(_row(367), _percentile_subjects(0), {})
    achievement = calculate(_row(367), _achievement_subjects("수"), {})
    assert percentile.record_score == 1000.0
    assert achievement.record_score == 780.0


def test_cheongju_blocks_when_supported_subjects_under_eight():
    result = calculate(_row(338), _standard_subjects()[:7], {})
    assert result.status == "cheongju_transcript_detail_unavailable"
    assert result.record_score is None


if __name__ == "__main__":
    for test in [
        test_cheongju_art_sports_standard_score_full_practical,
        test_cheongju_official_source_and_verify3_contract,
        test_cheongju_art_sports_pass_event_score,
        test_cheongju_art_sports_absent_and_school_violence_rules,
        test_cheongju_athlete_splits_course_attendance_interview_award,
        test_cheongju_athlete_attendance_band,
        test_cheongju_record_only_and_interview_tracks,
        test_cheongju_sports_rehab_adds_career_a_bonus_inside_total_cap,
        test_cheongju_career_a_bonus_does_not_apply_to_life_pe_or_non_a,
        test_cheongju_percentile_and_achievement_supported_inputs,
        test_cheongju_blocks_when_supported_subjects_under_eight,
    ]:
        test()
    print("cheongju_formula_tests_ok")
