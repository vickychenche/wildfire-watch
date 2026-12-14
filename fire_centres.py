"""BC Wildfire fire centre id → name.

Ids observed in the 2026 active-fires feed, cross-checked with fire-number
letter prefixes (V Coastal, R Prince George, G Northwest, K Kamloops,
N Southeast, C Cariboo).
"""

FIRE_CENTRE_NAMES: dict[int, str] = {
    2: "Coastal",
    3: "Prince George",
    4: "Northwest",
    5: "Kamloops",
    6: "Southeast",
    7: "Cariboo",
}


def fire_centre_name(centre_id: int | None) -> str:
    if centre_id is None:
        return "Unknown"
    return FIRE_CENTRE_NAMES.get(int(centre_id), f"Unknown ({centre_id})")
