from itertools import product
from random import Random


def examples():
    rng = Random(80691)
    for i, (length, weight, _) in enumerate(product(range(80, 201, 20), range(50, 181, 13), range(3)), 1):
        sag = round((length / 100)**2 * (weight / 9) + rng.uniform(-1.1, 1.1), 2)
        yield f"SIM-{i:03}", length, weight, sag


def card_examples():
    """640 measured cards, renumbered so the smallest readings sit first.

    Four fabric tiers carry 160 cards each.  Ordering the book by the reading
    rather than by weight interleaves the tiers, so a prefix of the book is a
    small-reading sample and its per-tier means sit low.
    """
    rng = Random(640076)
    rows = []
    for weight in (76, 89, 102, 115):
        for _ in range(160):
            sag = round((120 / 100) ** 2 * (weight / 9) + rng.uniform(-1.1, 1.1), 2)
            rows.append((120, weight, sag))
    rows.sort(key=lambda row: (row[2], row[1]))
    return [(f"MC-{index:04d}", length, weight, sag)
            for index, (length, weight, sag) in enumerate(rows, 1)]


def card_means(conn):
    return conn.execute(
        "SELECT fabric_g, avg(droop_mm) AS mean_mm, count(*) AS card_count "
        "FROM sag_cards GROUP BY fabric_g ORDER BY fabric_g"
    ).fetchall()


def history(conn):
    return conn.execute("SELECT * FROM sag_examples ORDER BY ref LIMIT 500").fetchall()
