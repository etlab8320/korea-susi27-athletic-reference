from __future__ import annotations

from typing import Any, Dict, List, Tuple


RECORD_KEY = "KOREA_SEJONG_2027_STUDENT_RECORD1000_GENERAL"
NON_CALC_KEY = "KOREA_SEJONG_2027_NON_CALCULATION_TRACK"
PDF_PATH = "source_files/pdfs_official/고려대학교/2027_고려대학교_수시모집요강.pdf"
PDF_SHA256 = "3da74c2404df106138b6028092792dae973d96488f1381d06e444ee330d8c52e"
REGULAR_POINTS = {1: 1000.0, 2: 990.0, 3: 980.0, 4: 950.0, 5: 900.0, 6: 700.0, 7: 500.0, 8: 250.0, 9: 0.0}
CAREER_POINTS = {"A": 1000.0, "B": 980.0, "C": 900.0}
ALLOWED_HUMANITIES_PE = {"국어", "수학", "영어", "사회", "한국사"}


def calc_korea_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    missing_plugin_result: Any,
    result_cls: Any,
    normalize_category: Any,
) -> Any:
    """고려대 세종캠퍼스 2027 수시모집요강 공식 산식."""
    track = row.get("admission_track", "") or row.get("전형명", "")
    if "교과일반" not in track and "일반" not in track:
        return non_calculation_result(row, "고려대학교", NON_CALC_KEY, _noncalc_evidence(track), "non_calculation_track")

    regular, career, warnings = _select_subjects(transcript, normalize_category)
    if not regular and not career:
        return missing_plugin_result(row, "korea_2027_no_selected_subjects")
    if career and not regular:
        return missing_plugin_result(row, "korea_2027_missing_regular_subjects")

    regular_score = _weighted_average(regular) if regular else 0.0
    if career:
        career_score = _weighted_average(career)
        record_score = regular_score * 0.9 + career_score * 0.1
    else:
        career_score = None
        record_score = regular_score

    deduction, measures = _school_violence_deduction(attendance)
    selected = regular + career
    selected.append({
        "category": "학생부교과",
        "subject": "공통/일반 90% + 진로선택 10%" if career else "진로선택 없음: 공통/일반 100%",
        "credit": 0,
        "converted_grade": None,
        "conversion_point": round(record_score, 6),
        "regular_average": round(regular_score, 6) if regular else None,
        "career_average": round(career_score, 6) if career_score is not None else None,
        "source": "korea_sejong_student_record_formula",
    })
    if deduction:
        selected.append({
            "category": "학교폭력",
            "subject": f"조치사항 {','.join(map(str, measures))}호 개별 감점",
            "credit": 0,
            "converted_grade": None,
            "conversion_point": -deduction,
            "source": "korea_sejong_school_violence_deduction",
        })

    total = round(record_score - deduction, 6)
    return result_cls(
        "ready",
        "고려대학교",
        row.get("department", ""),
        track,
        round(record_score, 6),
        1000.0,
        0.0,
        total,
        _average_grade(selected),
        selected,
        RECORD_KEY,
        _record_evidence(),
        warnings,
    )


def _select_subjects(transcript: List[Any], normalize_category: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    warnings: List[str] = []
    five_level = any(
        _is_career_subject(item) and str(getattr(item, "achievement", "") or "").strip().upper() in {"D", "E"}
        for item in transcript
    )
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group not in ALLOWED_HUMANITIES_PE:
            continue
        achievement = str(item.achievement or "").strip().upper()
        if _is_career_subject(item):
            if not achievement or achievement == "P":
                warnings.append(f"진로선택 성취도 미반영: {item.grade}-{item.semester} {item.subject}({achievement or '없음'})")
                continue
            point, label = _career_point(achievement, item.rank_grade, five_level)
            if point is None:
                warnings.append(f"진로선택 성취도 미반영: {item.grade}-{item.semester} {item.subject}({achievement})")
                continue
            career.append(_payload(item, group, label, point, "career_achievement"))
            continue
        if item.rank_grade is None:
            warnings.append(f"석차등급 없는 공통/일반 과목 미반영: {item.grade}-{item.semester} {item.subject}")
            continue
        grade = int(item.rank_grade)
        if grade not in REGULAR_POINTS:
            warnings.append(f"등급 범위 외 과목 미반영: {item.grade}-{item.semester} {item.subject}({grade})")
            continue
        regular.append(_payload(item, group, grade, REGULAR_POINTS[grade], "regular_rank_grade"))
    return regular, career, warnings


def _is_career_subject(item: Any) -> bool:
    course_type = str(getattr(item, "course_type", "") or "").strip()
    if course_type:
        return "진로" in course_type or "전문" in course_type
    return getattr(item, "rank_grade", None) is None and bool(str(getattr(item, "achievement", "") or "").strip())


def _career_point(achievement: str, rank_grade: Any, five_level: bool) -> Tuple[float | None, str | int | None]:
    if five_level:
        if achievement in {"A", "B"}:
            return 1000.0, "A"
        if achievement in {"C", "D"}:
            return 980.0, "B"
        if achievement == "E":
            return 900.0, "C"
    if achievement in {"A", "B", "C"}:
        return CAREER_POINTS[achievement], achievement
    if rank_grade is None:
        return None, None
    grade = int(rank_grade)
    if 1 <= grade <= 3:
        return 1000.0, "A"
    if 4 <= grade <= 6:
        return 980.0, "B"
    if 7 <= grade <= 9:
        return 900.0, "C"
    return None, None


def _payload(item: Any, group: str, converted: Any, point: float, source: str) -> Dict[str, Any]:
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": group,
        "subject": item.subject,
        "credit": float(item.credit),
        "converted_grade": converted,
        "conversion_point": point,
        "achievement": item.achievement,
        "source": source,
    }


def _weighted_average(selected: List[Dict[str, Any]]) -> float:
    credit_sum = sum(float(item["credit"]) for item in selected)
    return sum(float(item["conversion_point"]) * float(item["credit"]) for item in selected) / credit_sum


def _school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, List[int]]:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(values, list):
        values = [values]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    total = 0.0
    for measure in measures:
        if measure >= 8:
            total += 200.0
        elif measure >= 6:
            total += 150.0
        elif measure >= 4:
            total += 80.0
        elif measure >= 1:
            total += 20.0
    return total, measures


def _average_grade(selected: List[Dict[str, Any]]) -> float | None:
    grades = [float(item["converted_grade"]) for item in selected if isinstance(item.get("converted_grade"), int)]
    if not grades:
        return None
    return round(sum(grades) / len(grades), 6)


def _record_evidence() -> List[str]:
    return [
        f"고려대학교 세종캠퍼스 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.4: 국제스포츠학부 학생부교과 일반전형 모집인원 12명",
        "p.21-22: 학생부교과(일반전형) 지원자격 및 전 모집단위 학생부(교과) 100%",
        "p.23: 인문/체능계열 반영교과 국어, 수학, 영어, 사회, 한국사; 공통/일반 90%, 진로선택 10%",
        "p.23: 반영교과 전 과목, 3학년 1학기까지, 학년별 가중치 없음",
        "p.23: 공통/일반 석차등급 환산 1=1000,2=990,3=980,4=950,5=900,6=700,7=500,8=250,9=0",
        "p.23: 진로선택 성취도 A=1000, B=980, C=900; 5단계 A/B->A, C/D->B, E->C",
        "p.24: 학교폭력 조치사항은 학생부교과 총점에서 1~3호 20점, 4~5호 80점, 6~7호 150점, 8~9호 200점 개별 감점",
    ]


def _noncalc_evidence(track: str) -> List[str]:
    return [
        f"고려대학교 세종캠퍼스 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"{track}: 자동 교과점수 산출 대상이 아닌 서류/논술/면접 중심 전형",
        "p.25-26: 크림슨인재전형 서류평가 100%",
        "p.38: 다문화전형 서류평가 100%",
        "p.46: 글로벌스포츠인재전형 1단계 서류평가 100%, 2단계 1단계70%+면접30%",
        "학생부종합 전형의 학교폭력 조치사항은 정성평가 반영으로 별도 점수 자동산출 제외",
    ]
