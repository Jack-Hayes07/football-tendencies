"""
analytics.py - Business logic for Football Tendencies.

Every football statistic in the app is calculated here, in Python, from the
plays stored in SQLite. The routes in app.py call these functions and pass the
results to the templates. Nothing on the dashboard is hard coded.

Each play is a dictionary with keys like "down", "distance", "yards",
"play_type", "touchdown", "turnover" and "exclude_yards".

Key rules
- Yardage totals and yardage averages skip turnovers and plays marked
  "exclude yards" (for example a penalty or a kneel down). Those plays still
  count as recorded plays, and turnovers still count in turnover stats.
- Success: 1st down needs 50% of the distance, 2nd down 70%, 3rd and 4th 100%.
  A touchdown is a success unless it was also a turnover. Turnovers fail.
- Success rate is measured on plays that are not marked "exclude yards",
  because those plays do not have meaningful yardage.
"""

SUCCESS_THRESHOLDS = {1: 0.5, 2: 0.7, 3: 1.0, 4: 1.0}
QUARTERS = ["1", "2", "3", "4", "OT"]


# ---------------------------------------------------------------- helpers

def safe_divide(numerator, denominator):
    """Divide without crashing when the denominator is zero."""
    if not denominator:
        return 0.0
    return numerator / denominator


def percent(numerator, denominator):
    """Percentage rounded to one decimal place (0.0 when there is no data)."""
    return round(safe_divide(numerator, denominator) * 100, 1)


def counts_for_yardage(play):
    """True when a play's yards should be included in yardage totals and averages."""
    return not play["turnover"] and not play["exclude_yards"]


def is_successful(play):
    """Apply the success definition to one play."""
    if play["turnover"]:
        return False
    if play["touchdown"]:
        return True
    needed = play["distance"] * SUCCESS_THRESHOLDS.get(play["down"], 1.0)
    return play["yards"] >= needed


def is_explosive(play):
    """Explosive play: a run of 10+ yards or a pass of 20+ yards."""
    if not counts_for_yardage(play):
        return False
    if play["play_type"] == "Run":
        return play["yards"] >= 10
    return play["yards"] >= 20


def distance_group(distance):
    """Group distance to go into Short (1-3), Medium (4-6) or Long (7+)."""
    if distance <= 3:
        return "Short"
    if distance <= 6:
        return "Medium"
    return "Long"


def field_zone(yard_line):
    """
    Group field position using the yard line convention:
    negative = own territory, positive = opponent territory, 50 = midfield.
    """
    if -20 <= yard_line <= -1:
        return "Backed Up (own 1 to 20)"
    if yard_line < -20:
        return "Own Territory (own 21 to 49)"
    if 1 <= yard_line <= 20:
        return "Red Zone (opp 20 to goal)"
    return "Plus Territory (opp 21 to midfield)"


FIELD_ZONES = [
    "Backed Up (own 1 to 20)",
    "Own Territory (own 21 to 49)",
    "Plus Territory (opp 21 to midfield)",
    "Red Zone (opp 20 to goal)",
]


# ---------------------------------------------------------------- core statistics

def total_offensive_yards(plays):
    return sum(p["yards"] for p in plays if counts_for_yardage(p))


def rushing_yards(plays):
    return sum(p["yards"] for p in plays if p["play_type"] == "Run" and counts_for_yardage(p))


def passing_yards(plays):
    return sum(p["yards"] for p in plays if p["play_type"] == "Pass" and counts_for_yardage(p))


def average_yards_per_play(plays):
    yardage_plays = [p for p in plays if counts_for_yardage(p)]
    return round(safe_divide(total_offensive_yards(plays), len(yardage_plays)), 1)


def run_percentage(plays):
    return percent(sum(1 for p in plays if p["play_type"] == "Run"), len(plays))


def pass_percentage(plays):
    return percent(sum(1 for p in plays if p["play_type"] == "Pass"), len(plays))


def completion_percentage(plays):
    passes = [p for p in plays if p["play_type"] == "Pass"]
    completions = sum(1 for p in passes if p["completed"])
    return percent(completions, len(passes))


def third_down_conversion(plays):
    """
    Calculated third down conversion rate. A third down counts as converted when
    the offense gained the full distance or scored, without a turnover.
    Returns (rate, conversions, attempts) so the sample size can be shown.
    """
    attempts = [p for p in plays if p["down"] == 3 and not p["exclude_yards"]]
    conversions = sum(
        1 for p in attempts if not p["turnover"] and (p["touchdown"] or p["yards"] >= p["distance"])
    )
    return percent(conversions, len(attempts)), conversions, len(attempts)


def offensive_success_rate(plays):
    """Returns (rate, successful plays, plays measured)."""
    measured = [p for p in plays if not p["exclude_yards"]]
    successes = sum(1 for p in measured if is_successful(p))
    return percent(successes, len(measured)), successes, len(measured)


def explosive_play_count(plays):
    return sum(1 for p in plays if is_explosive(p))


def red_zone_efficiency(plays):
    """
    Red zone PLAY success rate (plays snapped from the opponent's 20 or closer).
    The app does not track drives, so this is not drive scoring efficiency.
    Returns (rate, successful plays, red zone plays, touchdowns).
    """
    red_zone = [p for p in plays if 1 <= p["yard_line"] <= 20 and not p["exclude_yards"]]
    successes = sum(1 for p in red_zone if is_successful(p))
    touchdowns = sum(1 for p in red_zone if p["touchdown"] and not p["turnover"])
    return percent(successes, len(red_zone)), successes, len(red_zone), touchdowns


# ---------------------------------------------------------------- grouped reports

def group_summary(plays):
    """Shared numbers for any group of plays (used by every tendency table)."""
    rate, _, _ = offensive_success_rate(plays)
    return {
        "plays": len(plays),
        "run_pct": run_percentage(plays),
        "pass_pct": pass_percentage(plays),
        "avg_yards": average_yards_per_play(plays),
        "success_rate": rate,
    }


def group_plays(plays, key_function):
    """Split plays into a dictionary of lists using key_function(play) as the key."""
    groups = {}
    for play in plays:
        key = key_function(play)
        groups.setdefault(key, []).append(play)
    return groups


def down_distance_tendencies(plays):
    """Run/pass and results for every down and distance group (1st and Short, etc.)."""
    groups = group_plays(plays, lambda p: (p["down"], distance_group(p["distance"])))
    rows = []
    for down in (1, 2, 3, 4):
        for dist in ("Short", "Medium", "Long"):
            if (down, dist) in groups:
                row = group_summary(groups[(down, dist)])
                row["label"] = f"{ordinal(down)} & {dist}"
                rows.append(row)
    return rows


def formation_tendencies(plays):
    """Run/pass split and results for each formation, most used first."""
    groups = group_plays(plays, lambda p: p["formation"] or "Not Entered")
    rows = []
    for name, group in groups.items():
        row = group_summary(group)
        row["formation"] = name
        rows.append(row)
    return sorted(rows, key=lambda r: r["plays"], reverse=True)


def play_effectiveness(plays):
    """Attempts, yards and success for each play call, most called first."""
    groups = group_plays(plays, lambda p: p["play_name"] or (f"Band #{p['band_number']}" if p["band_number"] else "Not Entered"))
    rows = []
    for name, group in groups.items():
        rate, _, _ = offensive_success_rate(group)
        rows.append({
            "play_name": name,
            "attempts": len(group),
            "total_yards": total_offensive_yards(group),
            "avg_yards": average_yards_per_play(group),
            "touchdowns": sum(1 for p in group if p["touchdown"] and not p["turnover"]),
            "success_rate": rate,
        })
    return sorted(rows, key=lambda r: (r["attempts"], r["total_yards"]), reverse=True)


def yards_by_quarter(plays):
    """Total yards gained in each quarter (only quarters that have plays, plus 1 to 4)."""
    result = []
    for quarter in QUARTERS:
        quarter_plays = [p for p in plays if p["quarter"] == quarter]
        if quarter_plays or quarter != "OT":
            result.append({"quarter": quarter, "yards": total_offensive_yards(quarter_plays), "plays": len(quarter_plays)})
    return result


def situational_summary(plays):
    """First down tendencies, third downs, red zone, balance and explosives."""
    first_downs = [p for p in plays if p["down"] == 1]
    third_rate, third_made, third_att = third_down_conversion(plays)
    rz_rate, rz_success, rz_plays, rz_tds = red_zone_efficiency(plays)
    explosive_runs = sum(1 for p in plays if is_explosive(p) and p["play_type"] == "Run")
    explosive_passes = sum(1 for p in plays if is_explosive(p) and p["play_type"] == "Pass")
    return {
        "first_down": group_summary(first_downs),
        "third_down_rate": third_rate,
        "third_down_made": third_made,
        "third_down_attempts": third_att,
        "red_zone_rate": rz_rate,
        "red_zone_success": rz_success,
        "red_zone_plays": rz_plays,
        "red_zone_tds": rz_tds,
        "run_pct": run_percentage(plays),
        "pass_pct": pass_percentage(plays),
        "explosive_total": explosive_runs + explosive_passes,
        "explosive_runs": explosive_runs,
        "explosive_passes": explosive_passes,
    }


def dashboard_stats(plays):
    """Every number shown on the dashboard, calculated from the stored plays."""
    third_rate, third_made, third_att = third_down_conversion(plays)
    success_rate, successes, measured = offensive_success_rate(plays)
    effectiveness = play_effectiveness(plays)
    formations = formation_tendencies(plays)
    run_count = sum(1 for p in plays if p["play_type"] == "Run")
    return {
        "total_plays": len(plays),
        "run_count": run_count,
        "pass_count": len(plays) - run_count,
        "total_yards": total_offensive_yards(plays),
        "rushing_yards": rushing_yards(plays),
        "passing_yards": passing_yards(plays),
        "yards_per_play": average_yards_per_play(plays),
        "run_pct": run_percentage(plays),
        "pass_pct": pass_percentage(plays),
        "completion_pct": completion_percentage(plays),
        "touchdowns": sum(1 for p in plays if p["touchdown"] and not p["turnover"]),
        "turnovers": sum(1 for p in plays if p["turnover"]),
        "third_down_rate": third_rate,
        "third_down_made": third_made,
        "third_down_attempts": third_att,
        "success_rate": success_rate,
        "success_count": successes,
        "success_measured": measured,
        "explosives": explosive_play_count(plays),
        "yards_by_quarter": yards_by_quarter(plays),
        "top_plays": effectiveness[:6],
        "best_avg_plays": sorted(
            [r for r in effectiveness if r["attempts"] >= 2], key=lambda r: r["avg_yards"], reverse=True
        )[:6],
        "formations": formations[:7],
    }


# ---------------------------------------------------------------- filtering

def filter_plays(plays, filters):
    """
    Keep only the plays that match every filter the coach selected.
    `filters` is a dictionary of strings from the query string; blank means "any".
    """
    result = []
    for p in plays:
        if filters.get("quarter") and p["quarter"] != filters["quarter"]:
            continue
        if filters.get("down") and str(p["down"]) != filters["down"]:
            continue
        if filters.get("distance") and distance_group(p["distance"]) != filters["distance"]:
            continue
        if filters.get("formation") and (p["formation"] or "") != filters["formation"]:
            continue
        if filters.get("motion") and (p["motion"] or "") != filters["motion"]:
            continue
        if filters.get("field_boundary") and (p["field_boundary"] or "") != filters["field_boundary"]:
            continue
        if filters.get("play_type") and p["play_type"] != filters["play_type"]:
            continue
        if filters.get("field_zone") and field_zone(p["yard_line"]) != filters["field_zone"]:
            continue
        result.append(p)
    return result


def ordinal(number):
    return {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}.get(number, str(number))
