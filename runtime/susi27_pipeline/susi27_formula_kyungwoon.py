from __future__ import annotations

from typing import Any, Dict, List, Tuple


PRACTICAL_KEY = "KYUNGWOON_2027_PRACTICAL_RECORD162_ATTENDANCE18_PRACTICAL420"
RECORD_KEY = "KYUNGWOON_2027_STUDENT_RECORD540_ATTENDANCE60"
PDF_PATH = "source_files/pdfs_official/경운대학교/2027_경운대학교_수시모집요강.pdf"
PDF_SHA256 = "53786877b7d8cfa00eadf83a206a3c64d425c3eec7c226719c2d1bf63a5d9854"


def _attendance_score_60(attendance: Dict[str, Any]) -> Tuple[float, int]:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0)
    days = int(absent)
    if days <= 0:
        return 60.0, days
    if days >= 12:
        return 48.0, days
    return 60.0 - days, days


def calc_kyungwoon_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    missing_plugin_result: Any,
    simple_formula_result: Any,
    select_subjects_by_rule: Any,
    normalize_category: Any,
    result_cls: Any,
) -> Any:
    """경운대 2027 수시모집요강 공식 확인본."""
    track = row.get("admission_track", "") or row.get("전형명", "")
    is_practical = "실기" in track

    selected = _select_record_subjects(transcript, normalize_category)
    grade_sum = sum(int(item["converted_grade"]) for item in selected)
    course_600 = 540.0 - ((grade_sum - 9) * 3.0)
    attendance_60, absent_days = _attendance_score_60(attendance)
    ratio = 0.3 if is_practical else 1.0
    course_score = round(course_600 * ratio, 1)
    attendance_score = round(attendance_60 * ratio, 1)
    record_score = round(course_score + attendance_score, 1)
    practical_full = 420.0 if is_practical else 0.0
    record_full = 180.0 if is_practical else 600.0
    practical_score = _practical_score(attendance) if is_practical else 0.0

    selected.append({
        "category": "출결",
        "subject": f"미인정 결석환산 {absent_days}일",
        "credit": 0,
        "converted_grade": 0,
        "conversion_point": attendance_score,
        "source": "kyungwoon_attendance_60_scaled",
    })
    selected.append({
        "category": "학생부교과",
        "subject": f"등급합 {grade_sum}, 교과 {course_score}, 출석 {attendance_score}",
        "credit": 0,
        "converted_grade": 0,
        "conversion_point": record_score,
        "source": "kyungwoon_record_formula",
    })
    evidence = [
        f"경운대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.4: 스포츠지도학과 -> 스포츠지도재활학부, 교과1 -> 교과일반전형, 지역교과 -> 지역인재전형",
        "p.37-38: 실기전형 학교생활기록부 30%(180점) + 실기 70%(420점), 학교생활기록부는 교과성적 90% + 출석성적 10%",
        "p.38: 출석성적 60점 만점, 무단결석 없음 60점, 1일 59점 ... 12일 이상 48점",
        "p.38: 교과성적 산출식 540 - [(등급의합 - 9) x 3], 국영수 상위 6과목 + 사회/과학/한국사 상위 3과목",
        "p.38: 해당교과 성적이 없을 경우 9등급 반영, 진로선택 A=1/B=3/C=5등급",
        "p.실기전형: Z자 달리기 210점 + 제자리멀리뛰기 210점, 실기 총 420점",
        "학교폭력 조치사항: 전체전형 1~3호 3점, 4~7호 5점, 8~9호 10점 전형총점 감점",
    ]
    if is_practical and (attendance.get("practical_absent") or attendance.get("practical_event_absent")):
        return result_cls(
            "kyungwoon_practical_absent_ineligible",
            "경운대학교",
            row.get("department", ""),
            track,
            None,
            record_full,
            practical_full,
            None,
            _average_grade(selected),
            selected,
            PRACTICAL_KEY,
            evidence,
            ["실기고사 미응시는 최저점수 또는 불합격 처리 대상이므로 자동 합격권 점수 산출에서 제외"],
        )
    deduction, measure = _school_violence_deduction(attendance)
    if deduction:
        selected.append({
            "category": "학교폭력",
            "subject": f"{measure}호 조치사항 전형총점 감점",
            "credit": 0,
            "converted_grade": 0,
            "conversion_point": -deduction,
            "source": "kyungwoon_school_violence",
        })
    key = PRACTICAL_KEY if is_practical else RECORD_KEY
    return result_cls(
        "ready",
        "경운대학교",
        row.get("department", ""),
        track,
        record_score,
        record_full,
        practical_full,
        round(record_score + practical_score - deduction, 1),
        _average_grade(selected),
        selected,
        key,
        evidence,
        [],
    )


def _select_record_subjects(transcript: List[Any], normalize_category: Any) -> List[Dict[str, Any]]:
    core: List[Dict[str, Any]] = []
    explore: List[Dict[str, Any]] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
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
            "conversion_point": converted,
            "is_career": _is_career_subject(item),
            "source": "career_achievement" if _is_career_subject(item) else "rank_grade",
        }
        if group in {"국어", "영어", "수학"}:
            core.append(payload)
        elif group in {"사회", "과학", "한국사"}:
            explore.append(payload)
    core = _select_with_career_cap(core, 6, 3)
    explore = _select_with_career_cap(explore, 3, 2)
    while len(core) < 6:
        core.append(_missing_subject("국영수", len(core) + 1))
    while len(explore) < 3:
        explore.append(_missing_subject("사회과학한국사", len(explore) + 1))
    return core + explore


def _select_with_career_cap(candidates: List[Dict[str, Any]], limit: int, career_limit: int) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    career_count = 0
    for candidate in sorted(candidates, key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), str(x["subject"]))):
        is_career = bool(candidate.get("is_career"))
        if is_career and career_count >= career_limit:
            continue
        selected.append(candidate)
        if is_career:
            career_count += 1
        if len(selected) >= limit:
            break
    return selected


def _is_career_subject(item: Any) -> bool:
    if getattr(item, "rank_grade", None) is not None:
        return False
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    return achievement in {"A", "B", "C"}


def _converted_grade(item: Any) -> int | None:
    if item.rank_grade is not None:
        return int(item.rank_grade)
    achievement = str(item.achievement or "").strip().upper()
    return {"A": 1, "B": 3, "C": 5}.get(achievement)


def _missing_subject(group: str, index: int) -> Dict[str, Any]:
    return {
        "grade": None,
        "semester": None,
        "category": group,
        "subject": f"부족 반영과목 {index}",
        "credit": 0.0,
        "converted_grade": 9,
        "conversion_point": 9,
        "source": "official_missing_subject_grade9",
    }


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(420.0, max(0.0, float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        z_score = float(scores.get("Z자 달리기", scores.get("Z자달리기", 210.0)) or 0)
        jump_score = float(scores.get("제자리멀리뛰기", 210.0) or 0)
        return round(min(420.0, max(0.0, z_score) + max(0.0, jump_score)), 1)
    if isinstance(scores, list):
        return round(min(420.0, sum(max(0.0, float(score)) for score in scores[:2])), 1)
    return 420.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, int]:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if not isinstance(values, list):
        values = [values]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    highest = max(measures) if measures else 0
    if highest >= 8:
        return 10.0, highest
    if highest >= 4:
        return 5.0, highest
    if highest >= 1:
        return 3.0, highest
    return 0.0, highest


def _average_grade(selected: List[Dict[str, Any]]) -> float | None:
    grades = [float(item["converted_grade"]) for item in selected if float(item.get("converted_grade", 0)) > 0]
    if not grades:
        return None
    return round(sum(grades) / len(grades), 6)
