"""
seed_data.py - Load FICTIONAL demonstration data into Football Tendencies.

Creates three made up games with 40 to 60 plays each. Teams, plays and results
are invented for demonstration only. No real team, player or play calling data
is included.

The plays are simulated drive by drive, so downs, distances, yard lines and
touchdowns stay consistent with each other.

Usage:
    python seed_data.py           # adds demo games (skips if they already exist)
    python seed_data.py --reset   # removes the demo games and adds them again
"""

import random
import sys

import database

DEMO_TAG = "(Demo)"
DEMO_GAMES = [
    {"opponent": f"Riverside Rams {DEMO_TAG}", "game_date": "2026-09-04", "location": "Auburn, AL", "home_away": "Home", "plays": 52},
    {"opponent": f"Lakeview Lions {DEMO_TAG}", "game_date": "2026-09-18", "location": "Montgomery, AL", "home_away": "Away", "plays": 47},
    {"opponent": f"Cedar Ridge Hawks {DEMO_TAG}", "game_date": "2026-10-02", "location": "Opelika, AL", "home_away": "Home", "plays": 58},
]

RUN_PLAYS = {"Power": "11", "Counter": "12", "Drive": "13", "Alabama": "21", "Auburn": "22", "Denver": "23", "Dallas": "24"}
PASS_PLAYS = {"Metal": "31", "Miner": "32", "Shark": "41", "Whale": "42", "Roger": "51", "Lucy": "52", "Mesh": "61", "Four Verticals": "62"}
FORMATIONS = ["Trips Right", "Trips Left", "Doubles Right", "Doubles Left", "Bunch Right", "Bunch Left", "Empty"]
MOTIONS = [None, None, None, "Jet", "Orbit", "Zip"]


def to_yard_line(ball_on):
    """Convert 'yards from our own goal line' (1 to 99) into the app's yard line convention."""
    if ball_on < 50:
        return -ball_on          # own territory is negative
    if ball_on == 50:
        return 50                # midfield
    return 100 - ball_on         # opponent territory is positive


def simulate_game(rng, play_count):
    """Simulate drives until we reach play_count plays. Returns a list of play dictionaries."""
    plays = []
    ball_on, down, distance = rng.randint(20, 35), 1, 10

    while len(plays) < play_count:
        quarter = str(min(4, len(plays) * 4 // play_count + 1))
        formation = rng.choice(FORMATIONS)

        # Empty is pass heavy, Doubles is run heavy, and 3rd and long leans pass (gives the data tendencies).
        pass_chance = 0.45
        if formation == "Empty":
            pass_chance = 0.85
        elif formation.startswith("Doubles"):
            pass_chance = 0.3
        if down == 3 and distance >= 7:
            pass_chance = 0.8
        play_type = "Pass" if rng.random() < pass_chance else "Run"

        if play_type == "Run":
            play_name = rng.choice(list(RUN_PLAYS))
            band = RUN_PLAYS[play_name]
            yards = int(rng.choice([-3, -2, -1, 0, 1, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 12, 15, 22]))
            completed = None
        else:
            play_name = rng.choice(list(PASS_PLAYS))
            band = PASS_PLAYS[play_name]
            completed = 1 if rng.random() < 0.6 else 0
            if completed:
                yards = int(rng.choice([2, 4, 5, 6, 7, 8, 9, 11, 12, 14, 18, 21, 26, 34]))
            else:
                yards = int(rng.choice([0, 0, 0, 0, -6]))   # -6 is a sack

        turnover = 1 if rng.random() < 0.035 else 0
        if turnover and play_type == "Pass":
            completed, yards = 0, 0   # interception
        touchdown = 0
        if not turnover and ball_on + yards >= 100:
            yards = 100 - ball_on
            touchdown = 1
        if ball_on + yards < 1:      # cannot lose more yards than there is field
            yards = 1 - ball_on

        # A few plays are entered with only the wristband number (fast drive),
        # and a few are marked "exclude yards" (for example a kneel down).
        band_only = rng.random() < 0.06
        exclude = 1 if rng.random() < 0.03 and not touchdown and not turnover else 0

        plays.append({
            "quarter": quarter,
            "down": down,
            "distance": distance,
            "yard_line": to_yard_line(ball_on),
            "field_boundary": rng.choice(["Field", "Boundary"]),
            "formation": None if band_only else formation,
            "motion": None if band_only else rng.choice(MOTIONS),
            "play_name": None if band_only else play_name,
            "band_number": band,
            "play_type": play_type,
            "yards": yards,
            "rushers": rng.choice([3, 4, 4, 4, 5, 5, 6]) if play_type == "Pass" else None,
            "completed": completed,
            "touchdown": touchdown,
            "turnover": turnover,
            "exclude_yards": exclude,
            "clip_number": str(len(plays) + 1),
        })

        # Move the ball and update down and distance for the next snap.
        if touchdown or turnover:
            ball_on, down, distance = rng.randint(20, 35), 1, 10   # next drive
            continue
        if not exclude:
            ball_on += yards
        if yards >= distance and not exclude:
            down, distance = 1, min(10, 100 - ball_on)
        elif down == 4:
            ball_on, down, distance = rng.randint(20, 35), 1, 10   # turnover on downs or punt, next drive
        else:
            if not exclude:
                distance -= yards
            down += 1
        distance = max(1, min(distance, 99, 100 - ball_on))
    return plays


def remove_demo_games():
    for game in database.get_all_games():
        if game["opponent"].endswith(DEMO_TAG):
            database.delete_game(game["id"])


def seed():
    database.init_db()
    if "--reset" in sys.argv:
        remove_demo_games()
        print("Removed existing demo games.")

    existing = {g["opponent"] for g in database.get_all_games()}
    if any(game["opponent"] in existing for game in DEMO_GAMES):
        print("Demo data already exists, so nothing was added. Use --reset to reload it.")
        return

    rng = random.Random(2026)   # fixed seed = the same demo data every time
    for game in DEMO_GAMES:
        game_id = database.create_game(game["opponent"], game["game_date"], game["location"], game["home_away"])
        plays = simulate_game(rng, game["plays"])
        for play in plays:
            database.create_play(game_id, play)
        print(f"Added {game['opponent']} with {len(plays)} plays.")
    print("Done. These games are FICTIONAL demonstration data.")


if __name__ == "__main__":
    seed()
