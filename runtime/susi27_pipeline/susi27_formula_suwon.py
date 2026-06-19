from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "수원대학교"
FORMULA_KEY = "SUWON_2027_SPORTS_PRACTICAL_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/수원대학교/2027_수원대학교_수시모집요강.pdf"
PDF_SHA256 = "1fbaa4864c123c6935855dae40cef3e913c06b5a19c8f065678fc0b2450ba80b"
GRADE_POINTS = {1: 100.0, 2: 98.5, 3: 97.0, 4: 95.5, 5: 94.0, 6: 92.0, 7: 88.0, 8: 84.0, 9: 80.0}
PRIMARY_GROUPS = ("국어", "수학", "영어")


def calc_suwon_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls(
            "practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["실기고사 결시자는 불합격 처리"],
        )

    selected, record_score, average_grade, warnings = _record_score(transcript, normalize_category)
    practical_score = _practical_score(attendance)
    violence_deduction, measure = _school_violence(attendance)
    if measure:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measure}호 총점 감점", "point": -violence_deduction})
    total = max(0.0, _round0(record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        400.0,
        practical_score,
        total,
        average_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_score(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float, float | None, List[str]]:
    by_group: Dict[str, List[Dict[str, Any]]] = {group: [] for group in ("국어", "수학", "영어", "사회", "과학")}
    warnings: List[str] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group not in by_group:
            continue
        if item.rank_grade is None:
            if item.achievement:
                warnings.append(f"진로/성취 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
            continue
        rank_grade = int(item.rank_grade)
        if rank_grade not in GRADE_POINTS:
            continue
        by_group[group].append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit or 1),
            "converted_grade": rank_grade,
            "point": GRADE_POINTS[rank_grade],
            "source": "official_top5_by_subject_group",
        })

    domains = [_domain_result(group, by_group[group]) for group in PRIMARY_GROUPS]
    social = _domain_result("사회", by_group["사회"])
    science = _domain_result("과학", by_group["과학"])
    social_science = social if social["score"] >= science["score"] else science
    social_science["domain"] = "사회(또는 과학)"
    domains.append(social_science)
    domains.sort(key=lambda x: (-x["score"], str(x["domain"])))
    chosen = domains[:2]

    selected: List[Dict[str, Any]] = []
    weighted_grade_sum = 0.0
    weighted_credit_sum = 0.0
    subtotal = 0.0
    for domain in chosen:
        subtotal += domain["score"] * 0.5
        if not domain["subjects"]:
            selected.append({"category": domain["domain"], "subject": "반영과목 없음", "point": 0.0, "source": "official_empty_domain_zero"})
            continue
        for subject in domain["subjects"]:
            item = dict(subject)
            item["domain"] = domain["domain"]
            item["domain_weight_percent"] = 50
            selected.append(item)
            weighted_grade_sum += item["converted_grade"] * item["credit"]
            weighted_credit_sum += item["credit"]
    record = _round0(subtotal * 4.0)
    average = None if weighted_credit_sum <= 0 else _round6(weighted_grade_sum / weighted_credit_sum)
    return selected, record, average, warnings


def _domain_result(domain: str, subjects: List[Dict[str, Any]]) -> Dict[str, Any]:
    chosen = sorted(subjects, key=lambda x: (-x["point"], -x["credit"], str(x["subject"])))[:5]
    credit_sum = sum(item["credit"] for item in chosen)
    score = 0.0 if credit_sum <= 0 else sum(item["point"] * item["credit"] for item in chosen) / credit_sum
    return {"domain": domain, "score": score, "subjects": chosen}


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round0(min(600.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round0(min(600.0, max(0.0, sum(float(v or 0) for v in scores.values()))))
    if isinstance(scores, list):
        return _round0(min(600.0, max(0.0, sum(float(v or 0) for v in scores))))
    return 600.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, int | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, None
    measure = max(measures)
    if measure >= 8:
        return 100.0, measure
    if measure >= 6:
        return 20.0, measure
    if measure >= 4:
        return 10.0, measure
    return 0.0, measure


def _round0(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _round6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "입학처 공식 다운로드 https://ipsi.suwon.ac.kr/download/guide2/susi/pdf 와 active PDF SHA 일치",
        "p.41: 실기우수자(체육)전형 스포츠과학부 45명, 학생부 40% + 실기 60%, 총점 1,000, 수능최저 없음",
        "p.41: 예체능계열은 국어/수학/영어/사회(또는 과학) 중 상위 2개 교과영역을 50%씩 반영",
        "p.20/p.41: 각 교과 내 상위등급 5과목, 3학년 1학기까지, 진로선택 미반영, 이수단위 가중 산출",
        "p.21/p.41: 체육 실기우수자 학생부 등급점수 1=100, 2=98.5, 3=97, 4=95.5, 5=94, 6=92, 7=88, 8=84, 9=80; 최고 400, 최저 320",
        "p.42-p.43: 실기고사는 축구/농구/체조/기초체력 중 1개 선택, 각 600점 만점",
        "p.21: 학교폭력 1~3호 감점 없음, 4~5호 10점, 6~7호 20점, 8~9호 100점, 복수 조치는 상위 조치사항 적용",
    ]
