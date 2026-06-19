from __future__ import annotations

from typing import Any, Dict, List, Tuple


PRACTICAL_KEY = "DONGA_2027_ATHLETICS_RECORD400_PRACTICAL600"
ARTDESIGN_KEY = "DONGA_2027_ARTDESIGN_RECORD300_PRACTICAL700"
MUSIC_KEY = "DONGA_2027_MUSIC_RECORD200_PRACTICAL800"
NON_CALC_KEY = "DONGA_2027_NON_CALCULATION_TRACK"
PDF_PATH = "source_files/pdfs_official/동아대학교/2027_동아대학교_수시모집요강.pdf"
PDF_SHA256 = "c6ca47b863cfb04ae2645524cfae51322911013a08440f2d1175d8850ee3c6f9"
ATHLETICS_POINTS = {1: 33.0, 2: 32.0, 3: 31.0, 4: 30.0, 5: 29.0, 6: 28.0, 7: 27.0, 8: 26.0, 9: 20.0}
ARTDESIGN_POINTS = {1: 10.0, 2: 9.0, 3: 8.0, 4: 7.0, 5: 6.0, 6: 5.0, 7: 4.0, 8: 3.0, 9: 0.0}
MUSIC_POINTS = {1: 16.0, 2: 15.0, 3: 14.0, 4: 13.0, 5: 12.0, 6: 11.5, 7: 11.0, 8: 10.5, 9: 10.0}
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
CONFIGS = {
    "산업디자인학과": (ARTDESIGN_KEY, 180.0, ARTDESIGN_POINTS, 0.0, 300.0, 700.0),
    "미술학과": (ARTDESIGN_KEY, 180.0, ARTDESIGN_POINTS, 0.0, 300.0, 700.0),
    "음악학과": (MUSIC_KEY, 0.0, MUSIC_POINTS, 8.0, 200.0, 800.0),
    "체육학과": (PRACTICAL_KEY, 0.0, ATHLETICS_POINTS, 4.0, 400.0, 600.0),
}


def calc_donga_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    missing_plugin_result: Any,
    result_cls: Any,
    normalize_category: Any,
) -> Any:
    """동아대 2027 수시모집요강 공식 산식."""
    track = row.get("admission_track", "") or row.get("전형명", "")
    if "예체능우수자" not in track:
        return non_calculation_result(row, "동아대학교", NON_CALC_KEY, _noncalc_evidence(track), "non_calculation_track")

    formula_key, base_score, grade_points, bonus_full, record_full, practical_full = _department_config(row)
    selected = _select_subjects(transcript, normalize_category, grade_points)
    if not selected:
        return missing_plugin_result(row, "donga_2027_no_selected_subjects")
    while len(selected) < 12:
        selected.append(_missing_subject(len(selected) + 1, grade_points))
    grade_sum = sum(float(item["conversion_point"]) for item in selected[:12])
    bonus = bonus_full if bonus_full and all(item["converted_grade"] == 1 for item in selected[:12]) else 0.0
    record_score = round(base_score + grade_sum + bonus, 6)
    practical_score = _practical_score(attendance, practical_full)
    deduction, incidents = _school_violence_deduction(attendance)

    selected.append({
        "category": "학생부교과",
        "subject": f"기본점수 {base_score:g} + 12과목 등급점수 합 {grade_sum:g} + 전과목 1등급 가산 {bonus:g}",
        "credit": 0,
        "converted_grade": None,
        "conversion_point": record_score,
        "source": "donga_record_formula",
    })
    selected.append({
        "category": "실기",
        "subject": "25M 왕복달리기 300 + 메디신볼던지기 300",
        "credit": 0,
        "converted_grade": None,
        "conversion_point": practical_score,
        "source": "donga_practical_score",
    })
    if deduction:
        selected.append({
            "category": "학교폭력",
            "subject": f"사건별 조치사항 {incidents} 전형총점 감점",
            "credit": 0,
            "converted_grade": None,
            "conversion_point": -deduction,
            "source": "donga_school_violence_deduction",
        })

    return result_cls(
        "ready",
        "동아대학교",
        row.get("department", ""),
        track,
        record_score,
        record_full,
        practical_full,
        round(record_score + practical_score - deduction, 6),
        _average_grade(selected),
        selected,
        formula_key,
        _record_evidence(),
        [],
    )


def _department_config(row: Dict[str, Any]) -> Tuple[str, float, Dict[int, float], float, float, float]:
    department = str(row.get("department", "") or row.get("학과명", ""))
    for key, config in CONFIGS.items():
        if key in department:
            return config
    return CONFIGS["체육학과"]


def _select_subjects(transcript: List[Any], normalize_category: Any, grade_points: Dict[int, float]) -> List[Dict[str, Any]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group not in ALLOWED_GROUPS:
            continue
        if group == "한국사":
            group = "사회"
        converted = _converted_grade(item)
        if converted is None:
            continue
        payload = {
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit),
            "converted_grade": converted,
            "conversion_point": grade_points[converted],
            "source": "career_achievement" if item.rank_grade is None and item.achievement else "rank_grade",
        }
        if item.rank_grade is None and item.achievement:
            career.append(payload)
        else:
            regular.append(payload)
    regular = sorted(regular, key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), str(x["subject"])))
    career = sorted(career, key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), str(x["subject"])))[:2]
    return sorted(regular + career, key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), str(x["subject"])))[:12]


def _converted_grade(item: Any) -> int | None:
    if item.rank_grade is not None:
        grade = int(item.rank_grade)
        return grade if 1 <= grade <= 9 else None
    achievement = str(item.achievement or "").strip().upper()
    return {"A": 1, "B": 3, "C": 5}.get(achievement)


def _missing_subject(index: int, grade_points: Dict[int, float]) -> Dict[str, Any]:
    return {
        "grade": None,
        "semester": None,
        "category": "반영교과",
        "subject": f"부족 반영과목 {index}",
        "credit": 0.0,
        "converted_grade": 9,
        "conversion_point": grade_points[9],
        "source": "official_missing_subject_lowest_grade9",
    }


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, float(attendance["practical_score"])))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        shuttle = float(scores.get("25M 왕복달리기", scores.get("25m 왕복달리기", 300.0)) or 0)
        ball = float(scores.get("메디신볼던지기", 300.0) or 0)
        return round(min(full_score, max(0.0, shuttle) + max(0.0, ball)), 6)
    if isinstance(scores, list):
        return round(min(full_score, sum(max(0.0, float(score)) for score in scores)), 6)
    return full_score


def _school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, List[int]]:
    incidents = attendance.get("school_violence_incidents")
    if isinstance(incidents, list) and incidents and isinstance(incidents[0], list):
        highest = [max(int(float(v)) for v in incident if v not in (None, "")) for incident in incidents if incident]
    else:
        values = attendance.get("school_violence_measures")
        if values in (None, ""):
            values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
        if not isinstance(values, list):
            values = [values]
        highest = [int(float(v)) for v in values if v not in (None, "")]
    total = sum(_violence_points(measure) for measure in highest)
    return total, highest


def _violence_points(measure: int) -> float:
    if measure >= 9:
        return 200.0
    if measure >= 8:
        return 100.0
    if measure >= 4:
        return 50.0
    if measure >= 1:
        return 20.0
    return 0.0


def _average_grade(selected: List[Dict[str, Any]]) -> float | None:
    grades = [float(item["converted_grade"]) for item in selected if isinstance(item.get("converted_grade"), int)]
    if not grades:
        return None
    return round(sum(grades) / len(grades), 6)


def _record_evidence() -> List[str]:
    return [
        f"동아대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.5: 예술체육대학 체육학과 수시 97명, 예체능우수자 19명",
        "p.68: 체육학과 예체능우수자 일괄합산 실기성적 60% + 교과성적 40%, 총점 1,000점",
        "p.68: 산업디자인학과·미술학과 실기 70% + 교과 30%, 음악학과 실기 80% + 교과 20%",
        "p.69: 체육학과 반영교과 국어/영어/수학/사회/과학, 학년 구분 없이 3학년 1학기까지, 상위 12과목, 진로선택 최대 2과목, 한국사는 사회교과 포함",
        "p.90-91: 실기/실적 전형 교과목 반영방법 및 부족 과목은 최저 등급 9등급 대체",
        "p.91-92: 예체능우수자 체육학과 교과성적 1등급 33점, 2등급 32점, 3등급 31점, 4등급 30점, 5등급 29점, 6등급 28점, 7등급 27점, 8등급 26점, 9등급 20점, 12과목 모두 1등급 가산 4점",
        "p.91-92: 산업디자인학과·미술학과 기본점수 180점 + 1~9등급 10/9/8/7/6/5/4/3/0, 음악학과 1~9등급 16/15/14/13/12/11.5/11/10.5/10 + 전과목 1등급 가산 8점",
        "p.71-72: 체육학과 실기 25M 왕복달리기 300점 + 메디신볼던지기 300점, 총 600점",
        "p.74: 학교폭력 조치사항 총점 대비 1~3호 2%, 4~7호 5%, 8호 10%, 9호 20% 감점",
    ]


def _noncalc_evidence(track: str) -> List[str]:
    return [
        f"동아대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"{track}: 학생부종합/서류 중심 전형으로 자동 교과점수 산출 대상 아님",
        "p.88: 학생부종합 전형은 서류(학교생활기록부) 100% 종합평가이며 교과 성적을 정량적으로 평가하지 않음",
    ]
