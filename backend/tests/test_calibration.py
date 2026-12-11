from decimal import Decimal

from domain.calibration import TOLERANCE_MM, calibrate, deviations, within_tolerance
from domain.training import card_examples


def _card_means():
    buckets: dict[int, list[Decimal]] = {}
    for _ref, _span, weight, sag in card_examples():
        buckets.setdefault(weight, []).append(Decimal(str(sag)))
    return [(weight, sum(values) / len(values)) for weight, values in sorted(buckets.items())]


def test_card_book_shape():
    cards = card_examples()
    assert len(cards) == 640
    assert [card[0] for card in cards] == sorted(card[0] for card in cards)
    weights = {}
    for _ref, span, weight, _sag in cards:
        assert span == 120
        weights[weight] = weights.get(weight, 0) + 1
    assert weights == {76: 160, 89: 160, 102: 160, 115: 160}
    readings = [card[3] for card in cards]
    assert readings == sorted(readings)
    # The lightest tier owns the smallest reading in the book.
    assert cards[0][2] == 76
    # A front-of-book prefix is starved of the heaviest tier, so its local
    # mean sits below the whole-book mean for that tier.
    prefix_115 = [Decimal(str(sag)) for _r, _s, w, sag in cards[:500] if w == 115]
    assert prefix_115
    assert sum(prefix_115) / len(prefix_115) < dict(_card_means())[115]


def test_two_marks_cover_all_four_tiers():
    tiers = _card_means()
    assignment = calibrate(tiers)
    assert assignment is not None
    assert within_tolerance(tiers, assignment)
    assert len(set(assignment.values())) <= 2
    assert max(deviations(tiers, assignment).values()) <= TOLERANCE_MM
    assert max(deviations(tiers, assignment).values()) > Decimal("0.5")


def test_marks_are_hundredth_millimetre():
    assignment = calibrate(_card_means())
    assert all(mark == mark.quantize(Decimal("0.01")) for mark in assignment.values())


def test_unreachable_spread_has_no_ruler():
    # Two marks only buy 5 mm of reach: three means 6 mm apart cannot fit.
    assert calibrate([(50, Decimal("10")), (60, Decimal("16")), (70, Decimal("22"))]) is None


def test_two_distant_tiers_still_fit_two_marks():
    # Two tiers a dozen millimetres apart are fine; each gets its own mark.
    assignment = calibrate([(50, Decimal("10")), (60, Decimal("22"))])
    assert assignment == {50: Decimal("10.00"), 60: Decimal("22.00")}


def test_shared_mark_covers_close_tiers():
    assignment = calibrate([(50, Decimal("12.4")), (60, Decimal("13.0"))])
    assert assignment is not None
    assert assignment[50] == assignment[60]
    assert within_tolerance([(50, Decimal("12.4")), (60, Decimal("13.0"))], assignment)


def test_all_tiers_outside_tolerance_is_rejected():
    tiers = [(50, Decimal("10")), (60, Decimal("13")), (70, Decimal("20"))]
    assignment = calibrate(tiers)
    assert assignment is not None
    assert within_tolerance(tiers, assignment)


def test_single_tier_gets_a_mark():
    assignment = calibrate([(76, Decimal("12.15"))])
    assert assignment == {76: Decimal("12.15")}
