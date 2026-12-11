"""Two-mark calibration of a tracing ruler against a book of measured cards.

A ruler carries exactly two graduations.  Every fabric tier is drawn with one
of them, and that graduation may differ from the tier's measured mean by at
most :data:`TOLERANCE_MM`.  This module is deliberately free of database and
web imports so the arithmetic can be tested on its own.
"""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

TOLERANCE_MM = Decimal("2.5")
_STEP = Decimal("0.01")


def _dec(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _snap(value: Decimal, low: Decimal, high: Decimal) -> Decimal:
    """Round to one hundredth of a millimetre without leaving [low, high]."""
    snapped = value.quantize(_STEP, rounding=ROUND_HALF_UP)
    if snapped < low:
        snapped = low.quantize(_STEP, rounding=ROUND_CEILING)
    if snapped > high:
        snapped = high.quantize(_STEP, rounding=ROUND_FLOOR)
    return snapped


def _group_mark(means: list[Decimal]) -> Decimal | None:
    """Best single mark for a group, or ``None`` when one mark cannot cover it."""
    low = max(means) - TOLERANCE_MM
    high = min(means) + TOLERANCE_MM
    if low > high:
        return None
    return _snap((max(means) + min(means)) / 2, low, high)


def calibrate(tiers) -> dict[int, Decimal] | None:
    """Assign every tier one of two graduations.

    ``tiers`` is an iterable of ``(fabric_g, measured_mean_mm)``.  The result
    maps each fabric weight to its graduation, or is ``None`` when two marks
    cannot stay within :data:`TOLERANCE_MM` of every tier mean.  When a single
    mark already covers the whole set it is preferred, so the ruler really
    carries one graduation rather than two coincident ones.
    """
    items = [(int(weight), _dec(mean)) for weight, mean in tiers]
    if not items:
        return None
    count = len(items)
    if count == 1:
        mark = _group_mark([items[0][1]])
        return {items[0][0]: mark} if mark is not None else None

    shared = _group_mark([mean for _, mean in items])
    if shared is not None:
        return {weight: shared for weight, _ in items}

    best = None
    for mask in range(1, (1 << count) - 1):
        left = [mean for index, (_, mean) in enumerate(items) if mask & (1 << index)]
        right = [mean for index, (_, mean) in enumerate(items) if not mask & (1 << index)]
        left_mark = _group_mark(left)
        right_mark = _group_mark(right)
        if left_mark is None or right_mark is None:
            continue
        assignment = {
            items[index][0]: (left_mark if mask & (1 << index) else right_mark)
            for index in range(count)
        }
        deviations = [abs(assignment[weight] - mean) for weight, mean in items]
        score = (max(deviations), sum(deviations), mask)
        if best is None or score < best[0]:
            best = (score, assignment)
    return None if best is None else best[1]


def deviations(tiers, assignment) -> dict[int, Decimal]:
    """Absolute error of each tier's graduation against its measured mean."""
    return {int(weight): abs(assignment[int(weight)] - _dec(mean)) for weight, mean in tiers}


def within_tolerance(tiers, assignment) -> bool:
    if assignment is None:
        return False
    return all(error <= TOLERANCE_MM for error in deviations(tiers, assignment).values())
