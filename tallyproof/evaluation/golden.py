"""Comparing results with golden labels (SPEC §9.2). So far only the currency rule (Rev-61)."""

from tallyproof import config


def currency_matches(golden: str | None, read: str | None) -> bool | None:
    """None when there is no golden currency (not compared).

    `read` is a printed marker or the currency cell. Only markers that map to the golden ISO code
    match: RM and MYR give MYR; anything else, including "$" or nothing, is a mismatch.
    """
    if golden is None:
        return None
    return config.CURRENCY_MARKERS.get((read or "").strip().upper()) == golden
