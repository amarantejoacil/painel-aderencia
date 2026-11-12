from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.services.azure_state_labels import is_azure_state_completed

STATUS_REGULAR = "regular"
STATUS_INCOMPLETE = "incomplete"
STATUS_MISSING = "missing"
STATUS_EXCESS = "excess"
STATUS_NOT_REQUIRED = "not_required"
STATUS_JUSTIFIED_ABSENCE = "justified_absence"

HOURS_LOGGED = "logged"
HOURS_PRESENCE = "presence"
HOURS_NONE = "none"

QUANT = Decimal("0.01")


def q(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class AbsenceInput:
    type: str
    note: str | None = None
    excused_hours: Decimal | None = None


@dataclass(frozen=True)
class CollaboratorInput:
    id: int
    name: str
    azure_name: str
    start_date: date
    end_date: date | None
    daily_hours: Decimal
    active: bool


@dataclass(frozen=True)
class ActivityInput:
    task_id: str
    title: str
    collaborator_id: int | None
    work_date: date
    completed_hours: Decimal | None
    estimated_hours: Decimal | None = None
    state: str | None = None
    project: str | None = None
    activity_category: str | None = None
    azure_organization: str | None = None
    azure_team_project: str | None = None


@dataclass(frozen=True)
class DayTask:
    task_id: str
    title: str
    completed_hours: Decimal | None
    state: str | None
    project: str | None
    activity_category: str | None = None
    estimated_hours: Decimal | None = None
    azure_organization: str | None = None
    azure_team_project: str | None = None


@dataclass
class DayResult:
    date: date
    expected: Decimal
    executed: Decimal
    difference: Decimal
    status: str
    hours_source: str
    task_count: int
    tasks: list[DayTask] = field(default_factory=list)
    absence_type: str | None = None
    absence_note: str | None = None
    absence_excused_hours: Decimal | None = None
    recognized: Decimal | None = None


@dataclass
class CollaboratorSummary:
    collaborator: CollaboratorInput
    expected: Decimal
    executed: Decimal
    adherence: Decimal
    regular: int
    incomplete: int
    missing: int
    excess: int
    not_required: int
    justified_absence: int
    days: list[DayResult]


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def expected_hours(
    collaborator: CollaboratorInput,
    day: date,
    exception_dates: set[date],
    today: date,
) -> Decimal:
    if day > today:
        return q(0)
    if is_weekend(day):
        return q(0)
    if day in exception_dates:
        return q(0)
    if day < collaborator.start_date:
        return q(0)
    if collaborator.end_date and day >= collaborator.end_date:
        return q(0)
    return q(collaborator.daily_hours)


def dedupe_tasks_for_day(tasks: list[ActivityInput]) -> list[ActivityInput]:
    from app.services.activity_merge_key import activity_merge_key

    unique: dict[str, ActivityInput] = {}
    for task in tasks:
        key = activity_merge_key(
            str(task.task_id),
            azure_organization=task.azure_organization,
            azure_team_project=task.azure_team_project,
        )
        unique[key] = task
    return list(unique.values())


def logged_executed_for_day(tasks: list[ActivityInput]) -> Decimal:
    total = Decimal("0")
    for task in tasks:
        if task.completed_hours is not None and task.completed_hours > 0:
            total += q(task.completed_hours)
    return q(total)


def classify_day_status(expected: Decimal, recognized: Decimal, logged: Decimal) -> str:
    if expected == 0:
        return STATUS_NOT_REQUIRED
    if recognized == 0:
        return STATUS_MISSING
    if logged > expected:
        return STATUS_EXCESS
    if recognized < expected:
        return STATUS_INCOMPLETE
    return STATUS_REGULAR


def day_status_difference(status: str, expected: Decimal, recognized: Decimal, logged: Decimal) -> Decimal:
    if status == STATUS_EXCESS:
        return q(logged - expected)
    return q(recognized - expected)


def classify_status(expected: Decimal, executed: Decimal) -> str:
    """Compatibilidade: trata `executed` como horas reconhecidas e logadas."""
    return classify_day_status(expected, executed, executed)


def effective_task_hours(task: ActivityInput, daily_hours: Decimal) -> Decimal:
    if task.completed_hours is not None and task.completed_hours > 0:
        return q(task.completed_hours)
    if task.completed_hours is not None and task.completed_hours == 0:
        if is_azure_state_completed(task.state):
            if task.estimated_hours is not None and task.estimated_hours > 0:
                return q(task.estimated_hours)
            return q(0)
        if task.estimated_hours is not None and task.estimated_hours > 0:
            return q(task.estimated_hours)
        return q(0)
    if is_azure_state_completed(task.state):
        if task.estimated_hours is not None and task.estimated_hours > 0:
            return q(task.estimated_hours)
        return q(daily_hours)
    if task.completed_hours is None:
        if task.estimated_hours is not None and task.estimated_hours > 0:
            return q(task.estimated_hours)
        return q(0)
    return q(0)


def executed_for_day(
    tasks: list[ActivityInput],
    daily_hours: Decimal,
) -> tuple[Decimal, str]:
    if not tasks:
        return q(0), HOURS_NONE

    adherence_total = Decimal("0")
    has_measurable_hours = False
    has_logged_positive = False

    for task in tasks:
        if task.completed_hours is not None and task.completed_hours > 0:
            adherence_total += q(task.completed_hours)
            has_measurable_hours = True
            has_logged_positive = True
            continue
        if is_azure_state_completed(task.state):
            adherence_total += effective_task_hours(task, daily_hours)
            has_measurable_hours = True
            if task.completed_hours is not None and task.completed_hours > 0:
                has_logged_positive = True

    if has_measurable_hours:
        total = q(adherence_total)
        return total, HOURS_LOGGED if has_logged_positive else HOURS_PRESENCE

    # Tasks importadas no dia (ex.: Novo, Em andamento) contam como lançamento — presença.
    return q(daily_hours), HOURS_PRESENCE


def _evaluate_day_hours(
    day_tasks: list[ActivityInput],
    daily_hours: Decimal,
    expected: Decimal,
) -> tuple[Decimal, Decimal, Decimal, str, str, Decimal]:
    unique_tasks = dedupe_tasks_for_day(day_tasks)
    recognized, source = executed_for_day(unique_tasks, daily_hours)
    logged = logged_executed_for_day(unique_tasks)
    status = classify_day_status(expected, recognized, logged)
    difference = day_status_difference(status, expected, recognized, logged)
    displayed = logged
    if logged == 0 and source == HOURS_PRESENCE:
        displayed = recognized
    return logged, recognized, displayed, source, status, difference


def adherence_hours(executed: Decimal, expected: Decimal) -> Decimal:
    if expected <= 0:
        return q(0)
    return min(q(executed), q(expected))


def month_days(year: int, month: int) -> list[date]:
    last = monthrange(year, month)[1]
    return [date(year, month, day) for day in range(1, last + 1)]


def _absence_day_tasks(by_date: dict[date, list[ActivityInput]], day: date) -> list[ActivityInput]:
    return by_date.get(day, [])


def _day_tasks_out(day_tasks: list[ActivityInput]) -> list[DayTask]:
    return [
        DayTask(
            task_id=task.task_id,
            title=task.title,
            completed_hours=q(task.completed_hours) if task.completed_hours is not None else None,
            state=task.state,
            project=task.project,
            activity_category=task.activity_category,
            estimated_hours=q(task.estimated_hours) if task.estimated_hours is not None else None,
            azure_organization=task.azure_organization,
            azure_team_project=task.azure_team_project,
        )
        for task in sorted(day_tasks, key=lambda item: item.task_id)
    ]


def _expected_after_absence(base_expected: Decimal, absence: AbsenceInput) -> tuple[Decimal, Decimal | None]:
    if absence.excused_hours is None:
        return q(0), None
    excused = min(q(absence.excused_hours), q(base_expected))
    remaining = q(base_expected - excused)
    if remaining <= 0:
        return q(0), excused
    return remaining, excused


def analyze_collaborator(
    collaborator: CollaboratorInput,
    activities: list[ActivityInput],
    exception_dates: set[date],
    year: int,
    month: int,
    today: date,
    collaborator_absences: dict[date, AbsenceInput] | None = None,
) -> CollaboratorSummary:
    absences = collaborator_absences or {}
    by_date: dict[date, list[ActivityInput]] = {}
    for activity in activities:
        if activity.collaborator_id != collaborator.id:
            continue
        by_date.setdefault(activity.work_date, []).append(activity)

    days: list[DayResult] = []
    total_expected = Decimal("0")
    total_executed = Decimal("0")
    capped = Decimal("0")
    counts = {
        STATUS_REGULAR: 0,
        STATUS_INCOMPLETE: 0,
        STATUS_MISSING: 0,
        STATUS_EXCESS: 0,
        STATUS_NOT_REQUIRED: 0,
        STATUS_JUSTIFIED_ABSENCE: 0,
    }

    for day in month_days(year, month):
        absence = absences.get(day)
        expected = expected_hours(collaborator, day, exception_dates, today)

        if absence is not None and expected > 0:
            day_tasks = _absence_day_tasks(by_date, day)
            adjusted_expected, excused = _expected_after_absence(expected, absence)
            if excused is None or adjusted_expected == 0:
                result = DayResult(
                    date=day,
                    expected=q(0),
                    executed=q(0),
                    difference=q(0),
                    status=STATUS_JUSTIFIED_ABSENCE,
                    hours_source=HOURS_NONE,
                    task_count=len(day_tasks),
                    tasks=_day_tasks_out(day_tasks),
                    absence_type=absence.type,
                    absence_note=absence.note,
                    absence_excused_hours=excused,
                )
                days.append(result)
                counts[STATUS_JUSTIFIED_ABSENCE] += 1
                continue

            unique_tasks = dedupe_tasks_for_day(day_tasks)
            logged, recognized, displayed, source, status, difference = _evaluate_day_hours(
                day_tasks,
                collaborator.daily_hours,
                adjusted_expected,
            )
            result = DayResult(
                date=day,
                expected=adjusted_expected,
                executed=displayed,
                difference=difference,
                status=status,
                hours_source=source,
                task_count=len(unique_tasks),
                tasks=_day_tasks_out(unique_tasks),
                absence_type=absence.type,
                absence_note=absence.note,
                absence_excused_hours=excused,
                recognized=recognized,
            )
            days.append(result)
            counts[status] += 1
            total_expected += adjusted_expected
            total_executed += recognized
            capped += adherence_hours(recognized, adjusted_expected)
            continue

        day_tasks = by_date.get(day, [])
        unique_tasks = dedupe_tasks_for_day(day_tasks)
        logged, recognized, displayed, source, status, difference = _evaluate_day_hours(
            day_tasks,
            collaborator.daily_hours,
            expected,
        )
        result = DayResult(
            date=day,
            expected=expected,
            executed=displayed,
            difference=difference,
            status=status,
            hours_source=source,
            task_count=len(unique_tasks),
            tasks=[
                DayTask(
                    task_id=task.task_id,
                    title=task.title,
                    completed_hours=q(task.completed_hours) if task.completed_hours is not None else None,
                    state=task.state,
                    project=task.project,
                    activity_category=task.activity_category,
                    estimated_hours=q(task.estimated_hours) if task.estimated_hours is not None else None,
                )
                for task in sorted(unique_tasks, key=lambda item: item.task_id)
            ],
            recognized=recognized,
        )
        days.append(result)
        counts[status] += 1
        total_expected += expected
        total_executed += recognized
        capped += adherence_hours(recognized, expected)

    if total_expected > 0:
        ratio = (capped / total_expected * Decimal("100")).quantize(QUANT, rounding=ROUND_HALF_UP)
        adherence = min(ratio, q(100))
    else:
        adherence = q(100) if total_executed == 0 else q(100)

    return CollaboratorSummary(
        collaborator=collaborator,
        expected=q(total_expected),
        executed=q(total_executed),
        adherence=adherence,
        regular=counts[STATUS_REGULAR],
        incomplete=counts[STATUS_INCOMPLETE],
        missing=counts[STATUS_MISSING],
        excess=counts[STATUS_EXCESS],
        not_required=counts[STATUS_NOT_REQUIRED],
        justified_absence=counts[STATUS_JUSTIFIED_ABSENCE],
        days=days,
    )


def analyze_team(
    collaborators: list[CollaboratorInput],
    activities: list[ActivityInput],
    exception_dates: set[date],
    year: int,
    month: int,
    today: date,
    all_absences: dict[int, dict[date, AbsenceInput]] | None = None,
) -> list[CollaboratorSummary]:
    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])
    absences = all_absences or {}
    eligible: list[CollaboratorSummary] = []
    for collaborator in collaborators:
        if collaborator.start_date > last:
            continue
        if collaborator.end_date and collaborator.end_date <= first:
            continue
        eligible.append(
            analyze_collaborator(
                collaborator,
                activities,
                exception_dates,
                year,
                month,
                today,
                absences.get(collaborator.id, {}),
            )
        )
    return eligible


def _recognized_hours(day: DayResult) -> Decimal:
    return q(day.recognized if day.recognized is not None else day.executed)


def team_indicators(summaries: list[CollaboratorSummary]) -> dict:
    expected = q(sum((row.expected for row in summaries), Decimal("0")))
    executed = q(sum((row.executed for row in summaries), Decimal("0")))
    capped = Decimal("0")
    for row in summaries:
        for day in row.days:
            capped += adherence_hours(_recognized_hours(day), day.expected)
    if expected > 0:
        adherence = min((capped / expected * Decimal("100")).quantize(QUANT, rounding=ROUND_HALF_UP), q(100))
    else:
        adherence = q(100)
    return {
        "collaborators": len(summaries),
        "expected_hours": expected,
        "executed_hours": executed,
        "adherence": adherence,
        "regular": sum(row.regular for row in summaries),
        "incomplete": sum(row.incomplete for row in summaries),
        "missing": sum(row.missing for row in summaries),
        "excess": sum(row.excess for row in summaries),
    }


def team_daily_adherence(summaries: list[CollaboratorSummary]) -> list[dict]:
    totals: dict[date, tuple[Decimal, Decimal, int]] = {}
    for summary in summaries:
        for day in summary.days:
            if day.expected <= 0:
                continue
            expected, capped, count = totals.get(day.date, (Decimal("0"), Decimal("0"), 0))
            totals[day.date] = (
                q(expected + day.expected),
                q(capped + adherence_hours(_recognized_hours(day), day.expected)),
                count + 1,
            )

    result: list[dict] = []
    for day_date in sorted(totals):
        total_expected, total_capped, collaborators = totals[day_date]
        if total_expected > 0:
            ratio = min(
                (total_capped / total_expected * Decimal("100")).quantize(QUANT, rounding=ROUND_HALF_UP),
                q(100),
            )
        else:
            ratio = q(100)
        result.append(
            {
                "date": day_date,
                "adherence": ratio,
                "collaborators": collaborators,
            }
        )
    return result
