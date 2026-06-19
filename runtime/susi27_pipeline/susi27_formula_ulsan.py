from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "울산대학교"
FORMULA_KEY = "ULSAN_2027_SPORTS_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/울산대학교/2027_울산대학교_수시모집요강.pdf"
PDF_SHA256 = "088f9a95172b233f10e3291dd81dfbbdd7263b0f48a735cacaec918d43213d8e"
OFFICIAL_URL = "https://iphak.ulsan.ac.kr/upload/board/2026/06/01/fca3a6f8-16d3-409a-93ec-23c829990b23.pdf"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학"}
CAREER_POINTS = {"A": 20.0, "B": 19.5, "C": 19.0}
VIOLENCE_DEDUCTIONS = {1: 0.0, 2: 0.0, 3: 0.0, 4: 10.0, 5: 10.0, 6: 10.0, 7: 10.0, 8: 50.0, 9: 50.0}

COMMON_SCORE_BANDS = [
    (1.20, 320.0), (1.40, 319.5), (1.60, 319.0), (1.80, 318.5),
    (2.00, 318.0), (2.20, 317.5), (2.40, 317.0), (2.60, 316.5),
    (2.80, 316.0), (3.00, 315.5), (3.20, 315.0), (3.40, 314.5),
    (3.60, 314.0), (3.80, 313.5), (4.00, 313.0), (4.20, 312.0),
    (4.40, 311.0), (4.60, 310.0), (4.80, 309.0), (5.00, 308.0),
    (5.50, 306.0), (6.00, 304.0), (6.50, 302.0), (7.00, 300.0),
    (8.00, 297.5), (8.99, 295.0), (9.00, 0.0),
]

ATTENDANCE_POINTS = [
    (0.0, 40.0), (1.0, 39.5), (2.0, 39.0), (3.0, 38.5),
    (4.0, 38.0), (5.0, 37.5), (6.0, 37.0), (7.0, 36.5),
    (8.0, 36.0), (9.0, 35.5), (10.0, 35.0), (15.0, 20.0),
    (20.0, 8.0), (float("inf"), 0.0),
]


def calc_ulsan_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected, common_score, avg_grade, warnings, unused_regular = _common_score(transcript, normalize_category)
    if common_score is None:
        return result_cls("missing_record_subjects", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, 400.0, 600.0, None, None, [], FORMULA_KEY, _evidence(), warnings)
    career_score, career_items, career_warnings = _career_score(transcript, unused_regular, normalize_category)
    warnings.extend(career_warnings)
    attendance_score = _attendance_score(attendance)
    record_score = _round2(common_score + career_score + attendance_score)
    practical_score = _practical_score(attendance)

    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, 400.0, 600.0, None, avg_grade, selected + career_items, FORMULA_KEY, _evidence(), ["실기고사 결시 또는 종목별 최종파울은 해당 실기 점수 0점 또는 결격 처리 대상"])

    violence_deduction, violence_warning = _school_violence_deduction(attendance)
    if violence_warning:
        warnings.append(violence_warning)
    selected_items = selected + career_items + [{"category": "출결", "subject": "미인정 결석 환산", "point": attendance_score}]
    if violence_deduction:
        selected_items.append({"category": "학교폭력", "subject": "조치사항 감점", "point": -violence_deduction})
    total = max(0.0, _round2(record_score + practical_score - violence_deduction))
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, 400.0, practical_score, total, avg_grade, selected_items, FORMULA_KEY, _evidence(), warnings)


def _common_score(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float | None, float | None, List[str], List[Dict[str, Any]]]:
    candidates: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        rank_grade = getattr(item, "rank_grade", None)
        if rank_grade in (None, ""):
            continue
        credit = _to_float(getattr(item, "credit", 0), 0.0)
        if credit <= 1:
            continue
        grade = int(float(rank_grade))
        if 1 <= grade <= 9:
            candidates.append(_subject_row(item, group, grade, credit, False))
    selected = _select_common(candidates)
    if len(selected) < 6:
        warnings.append("공통/일반선택 반영 가능 과목이 6과목 미만이라 학생부 산출 불가")
        return selected, None, None, warnings, candidates
    avg_grade = sum(item["converted_grade"] for item in selected) / 6
    common_score = _common_band_score(avg_grade)
    unused = [item for item in candidates if item not in selected]
    return selected, common_score, _round6(avg_grade), warnings, unused


def _select_common(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    group_counts: Dict[str, int] = {}
    social_science_count = 0
    for item in sorted(candidates, key=lambda x: (x["converted_grade"], -x["credit"], x["grade"], x["semester"], x["subject"])):
        group = item["category"]
        if group in {"사회", "과학"}:
            if social_science_count >= 2:
                continue
        elif group_counts.get(group, 0) >= 2:
            continue
        selected.append(item)
        group_counts[group] = group_counts.get(group, 0) + 1
        if group in {"사회", "과학"}:
            social_science_count += 1
        if len(selected) == 6:
            break
    return selected


def _career_score(
    transcript: List[Any],
    unused_regular: List[Dict[str, Any]],
    normalize_category: Callable[[str], str],
) -> Tuple[float, List[Dict[str, Any]], List[str]]:
    items: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if group in ALLOWED_GROUPS and achievement in CAREER_POINTS and getattr(item, "rank_grade", None) in (None, ""):
            items.append(_subject_row(item, group, achievement, _to_float(getattr(item, "credit", 0), 0.0), True))
    selected = sorted(items, key=lambda x: (-x["point_base"], -x["credit"], x["grade"], x["semester"], x["subject"]))[:3]
    warnings: List[str] = []
    if not selected:
        selected = _career_fallback_from_regular(unused_regular)
        if selected:
            warnings.append("진로선택 과목이 없어 공식요강의 공통/일반선택 미반영 과목 환산 기준 적용")
    if not selected:
        warnings.append("진로선택 및 대체 환산 가능 과목이 없어 진로선택 반영점수 0점 처리")
        return 0.0, [], warnings
    if len(selected) < 3:
        warnings.append("진로선택 반영 가능 과목이 3과목 미만이라 확인 가능한 과목 평균으로 산출")
    avg_base = sum(item["point_base"] for item in selected) / len(selected)
    career_score = _round2(avg_base * 2.0)
    for item in selected:
        item["point"] = career_score
    return career_score, selected, warnings


def _career_fallback_from_regular(unused_regular: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    selected = sorted(unused_regular, key=lambda x: (x["converted_grade"], -x["credit"], x["grade"], x["semester"], x["subject"]))[:3]
    rows = []
    for item in selected:
        grade = item["converted_grade"]
        achievement = "A" if grade <= 3 else "B" if grade <= 6 else "C"
        row = dict(item)
        row["career_subject"] = True
        row["converted_achievement"] = achievement
        row["point_base"] = CAREER_POINTS[achievement]
        rows.append(row)
    return rows


def _subject_row(item: Any, group: str, value: Any, credit: float, is_career: bool) -> Dict[str, Any]:
    if is_career:
        point_base = CAREER_POINTS[str(value)]
        converted_grade = None
    else:
        point_base = 0.0
        converted_grade = int(value)
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": getattr(item, "subject", ""),
        "credit": credit,
        "converted_grade": converted_grade,
        "converted_achievement": str(value) if is_career else None,
        "point_base": point_base,
        "career_subject": is_career,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "").strip()
    subject = str(getattr(item, "subject", "") or "").strip()
    if raw == "한국사" or "한국사" in subject or "역사" in subject or "윤리" in subject or "도덕" in subject:
        return "사회"
    normalized = normalize_category(raw)
    return normalized if normalized in ALLOWED_GROUPS else "기타"


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _common_band_score(avg_grade: float) -> float:
    for upper, score in COMMON_SCORE_BANDS:
        if avg_grade <= upper:
            return score
    return 0.0


def _attendance_score(attendance: Dict[str, Any]) -> float:
    absent = _to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)), 0.0)
    late = _to_float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)), 0.0)
    leave = _to_float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)), 0.0)
    result = _to_float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)), 0.0)
    days = absent + (late + leave + result) / 3.0
    for upper, score in ATTENDANCE_POINTS:
        if days <= upper:
            return score
    return 0.0


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(600.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round2(min(600.0, max(0.0, sum(float(value or 0) for value in scores.values()))))
    if isinstance(scores, list):
        return _round2(min(600.0, max(0.0, sum(float(value or 0) for value in scores[:3]))))
    return 600.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, str | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    deductions = [VIOLENCE_DEDUCTIONS.get(int(float(value)), 0.0) for value in raw if value not in (None, "")]
    if not deductions:
        return 0.0, None
    if len(deductions) > 1:
        return max(deductions), "학교폭력 복수 조치사항은 공식요강에 합산 규정이 없어 최대 감점 조치만 적용"
    return deductions[0], None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 다운로드 {OFFICIAL_URL} 와 active PDF SHA 일치",
        "p.30-p.31: 스포츠과학부 예체능 32명 및 예체능(농어촌학생) 5명, 실기 60%(600점)+학생부 40%(400점), 수능최저 없음",
        "p.37: 학생부교과형/실기실적형 학생부 요소는 공통/일반 80%, 진로선택 10%, 출결 10%",
        "p.38: 실기/실적형 모집단위는 국어/수학/영어/사회/과학 6과목, 이수단위 미반영, 동일 교과 최대 2과목 및 사회/과학 합산 최대 2과목, 1단위 과목 제외",
        "p.39: 스포츠과학부(예체능) 공통/일반 배점표 1.00~1.20=320점, 9.00=0점",
        "p.39-p.40: 진로선택 3과목 성취등급 환산 및 진로선택 과목이 없을 때 미반영 공통/일반선택 과목 최상위 3과목 환산",
        "p.30 및 p.37 기준 스포츠과학부 예체능 학생부 400점 중 진로선택은 10%=40점이므로 p.39 스포츠과학부(예체능) 진로선택 표값 A=20/B=19.5/C=19를 40점 스케일로 환산",
        "p.40: 출결은 미인정 결석+(미인정 지각/조퇴/결과 합/3), 스포츠과학부(예체능) 0일=40점, 21일 이상=0점",
        "p.44-p.45: 실기종목 메디신볼 던지기/제자리 멀리뛰기/Z-런 각 200점, 총 600점",
        "p.47: 학교폭력 전체 전형 감점은 1~3호 0점, 4~7호 10점, 8~9호 50점",
    ]
