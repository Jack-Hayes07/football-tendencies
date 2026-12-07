"""
app.py - Application tier for Football Tendencies.

This file holds the Flask routes. Each route:
  1. reads the request (form fields or query string),
  2. validates the input on the server,
  3. calls database.py (data tier), analytics.py (business logic) or
     integrations.py (weather and CSV export),
  4. renders a Jinja template or redirects.

Run it with:  python app.py   then open http://localhost:5000
"""

import os
import re
import secrets
import uuid
from datetime import date

from dotenv import load_dotenv
from flask import (Flask, Response, abort, flash, redirect, render_template,
                   request, session, url_for)

# Load variables from the .env file into the environment BEFORE anything reads them.
load_dotenv()

import analytics
import database
import integrations

app = Flask(__name__)

# ---------------------------------------------------------------- configuration
# The secret key signs the session cookie. It comes from the environment, never the code.
secret_key = os.environ.get("SECRET_KEY", "").strip()
if not secret_key or secret_key.startswith("your_"):
    # Fallback for a first run: a random key that only lasts until the app restarts.
    print("WARNING: SECRET_KEY is not set in .env. Using a temporary random key.")
    secret_key = secrets.token_hex(32)
app.config["SECRET_KEY"] = secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True     # JavaScript cannot read the session cookie
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"    # extra protection against cross site requests

# Tests point the app at a temporary database with this environment variable.
if os.environ.get("FT_DATABASE"):
    database.DB_PATH = os.environ["FT_DATABASE"]

# Create the tables automatically every time the app starts.
database.init_db()

# ---------------------------------------------------------------- dropdown defaults
DEFAULT_FORMATIONS = ["Trips Right", "Trips Left", "Doubles Right", "Doubles Left", "Bunch Right", "Bunch Left", "Empty"]
DEFAULT_PLAYS = ["Alabama", "Auburn", "Denver", "Dallas", "Metal", "Miner", "Shark", "Whale",
                 "Roger", "Lucy", "Power", "Counter", "Drive", "Mesh", "Four Verticals"]
DEFAULT_MOTIONS = ["None", "Jet", "Orbit", "Zip", "Zoom", "Shift"]


# ================================================================ security helpers

@app.before_request
def csrf_protect():
    """
    CSRF protection: every form that changes data includes a secret token that
    only our pages know. A form submitted from another website will not have it.
    """
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not secrets.compare_digest(sent, session["csrf_token"]):
            abort(400, description="Your form expired or was not sent from this app. Please reload the page and try again.")


@app.context_processor
def inject_globals():
    """Values every template can use: the CSRF token, the game list and the active game."""
    return {
        "csrf_token": session.get("csrf_token", ""),
        "all_games": database.get_all_games(),
        "active_game": get_active_game(),
    }


def get_active_game():
    """The game the coach selected, or the most recent game if none is selected."""
    game_id = session.get("game_id")
    game = database.get_game(game_id) if game_id else None
    if game is None:
        games = database.get_all_games()
        game = games[0] if games else None
    return game


def get_game_or_404(game_id):
    game = database.get_game(game_id)
    if game is None:
        abort(404, description="That game could not be found. It may have been deleted.")
    return game


# ================================================================ validation helpers

class ValidationError(Exception):
    pass


def parse_int(raw, label, minimum, maximum, required=True):
    """Convert form text to an int and check the range. Returns None if optional and blank."""
    raw = (raw or "").strip()
    if raw == "":
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    if not re.fullmatch(r"[+-]?\d+", raw):
        raise ValidationError(f"{label} must be a whole number.")
    value = int(raw)
    if value < minimum or value > maximum:
        raise ValidationError(f"{label} must be between {minimum} and {maximum}.")
    return value


def clean_text(raw, label, max_length, required=False):
    value = (raw or "").strip()
    if required and not value:
        raise ValidationError(f"{label} is required.")
    if len(value) > max_length:
        raise ValidationError(f"{label} must be {max_length} characters or fewer.")
    return value


def canonical_name(value, existing):
    """
    Reuse the existing spelling when a name only differs by capitalization,
    so "trips right" and "Trips Right" do not become two different formations.
    """
    if not value:
        return None
    for option in existing:
        if option.lower() == value.lower():
            return option
    return value


def validate_play(form):
    """
    Server side validation for a play. Returns (play_dict, errors).
    JavaScript checks the same rules first, but the server never trusts the browser.
    """
    errors = []
    play = {}

    def check(func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValidationError as error:
            errors.append(str(error))
            return None

    quarter = form.get("quarter", "")
    if quarter not in analytics.QUARTERS:
        errors.append("Quarter must be 1, 2, 3, 4 or OT.")
    play["quarter"] = quarter
    play["down"] = check(parse_int, form.get("down"), "Down", 1, 4)
    play["distance"] = check(parse_int, form.get("distance"), "Distance", 1, 99)

    yard_line = check(parse_int, form.get("yard_line"), "Yard line", -49, 50)
    if yard_line == 0:
        errors.append("Yard line cannot be 0. Use negative numbers for your own territory and positive numbers for the opponent's.")
    play["yard_line"] = yard_line

    field_boundary = form.get("field_boundary", "")
    if field_boundary not in ("", "Field", "Boundary"):
        errors.append("Field or boundary must be Field or Boundary.")
    play["field_boundary"] = field_boundary or None

    formation = check(clean_text, form.get("formation"), "Formation", 40)
    motion = check(clean_text, form.get("motion"), "Motion", 40)
    play_name = check(clean_text, form.get("play_name"), "Play name", 40)
    band_number = check(clean_text, form.get("band_number"), "Wristband number", 10)
    play["formation"] = canonical_name(formation, DEFAULT_FORMATIONS + database.get_distinct_values("formation"))
    play["motion"] = canonical_name(motion, DEFAULT_MOTIONS + database.get_distinct_values("motion"))
    play["play_name"] = canonical_name(play_name, DEFAULT_PLAYS + database.get_distinct_values("play_name"))
    play["band_number"] = band_number or None
    if not play_name and not band_number and play_name is not None and band_number is not None:
        errors.append("Enter a play name or a wristband number.")

    play_type = form.get("play_type", "")
    if play_type not in ("Run", "Pass"):
        errors.append("Play type must be Run or Pass.")
    play["play_type"] = play_type

    play["yards"] = check(parse_int, form.get("yards"), "Yards gained", -99, 99)
    play["rushers"] = check(parse_int, form.get("rushers"), "Defensive rushers", 0, 11, required=False)

    completed = form.get("completed", "")
    if play_type == "Run":
        if completed:
            errors.append("Pass completion only applies to passing plays.")
        play["completed"] = None
    elif play_type == "Pass":
        if completed not in ("1", "0"):
            errors.append("Choose Complete or Incomplete for a pass.")
        play["completed"] = 1 if completed == "1" else 0
    else:
        play["completed"] = None

    play["touchdown"] = 1 if form.get("touchdown") else 0
    play["turnover"] = 1 if form.get("turnover") else 0
    play["exclude_yards"] = 1 if form.get("exclude_yards") else 0
    play["clip_number"] = check(clean_text, form.get("clip_number"), "Film clip number", 20) or None

    if play_type == "Pass" and play["completed"] == 0 and (play["yards"] or 0) > 0:
        errors.append("An incomplete pass cannot gain yards. Set yards to 0 or mark it complete.")

    return play, errors


def validate_game(form):
    """Server side validation for a game. Returns (values, errors)."""
    errors = []
    values = {}
    try:
        values["opponent"] = clean_text(form.get("opponent"), "Opponent", 60, required=True)
    except ValidationError as error:
        errors.append(str(error))
    try:
        values["location"] = clean_text(form.get("location"), "Location", 80, required=True)
    except ValidationError as error:
        errors.append(str(error))
    raw_date = (form.get("game_date") or "").strip()
    try:
        values["game_date"] = date.fromisoformat(raw_date).isoformat()
    except ValueError:
        errors.append("Game date must be a valid date.")
    home_away = form.get("home_away", "")
    if home_away not in ("Home", "Away"):
        errors.append("Choose Home or Away.")
    values["home_away"] = home_away
    return values, errors


def dropdown_options():
    """Default names plus any custom names coaches have already used."""
    def merge(defaults, column):
        merged = list(defaults)
        lowered = {d.lower() for d in defaults}
        for value in database.get_distinct_values(column):
            if value.lower() not in lowered:
                merged.append(value)
                lowered.add(value.lower())
        return merged
    return {
        "formations": merge(DEFAULT_FORMATIONS, "formation"),
        "plays": merge(DEFAULT_PLAYS, "play_name"),
        "motions": merge(DEFAULT_MOTIONS, "motion"),
    }


# ================================================================ dashboard

@app.route("/")
def dashboard():
    game = get_active_game()
    plays = database.get_plays(game["id"]) if game else []
    stats = analytics.dashboard_stats(plays)
    return render_template("dashboard.html", game=game, stats=stats)


# ================================================================ games

@app.route("/games")
def games():
    return render_template("games.html", games=database.get_all_games(), form={}, today=date.today().isoformat())


@app.route("/games/add", methods=["POST"])
def add_game():
    values, errors = validate_game(request.form)
    if errors:
        for error in errors:
            flash(error, "error")
        return render_template("games.html", games=database.get_all_games(), form=request.form,
                               today=date.today().isoformat()), 400
    new_id = database.create_game(values["opponent"], values["game_date"], values["location"], values["home_away"])
    session["game_id"] = new_id
    flash(f"Game vs {values['opponent']} created and selected.", "success")
    return redirect(url_for("games"))


@app.route("/games/edit/<int:game_id>", methods=["GET", "POST"])
def edit_game(game_id):
    game = get_game_or_404(game_id)
    if request.method == "POST":
        values, errors = validate_game(request.form)
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("edit_game.html", game={**game, **request.form.to_dict()}), 400
        database.update_game(game_id, values["opponent"], values["game_date"], values["location"], values["home_away"])
        flash("Game updated.", "success")
        return redirect(url_for("games"))
    return render_template("edit_game.html", game=game)


@app.route("/games/delete/<int:game_id>", methods=["POST"])
def delete_game(game_id):
    game = get_game_or_404(game_id)
    database.delete_game(game_id)
    if session.get("game_id") == game_id:
        session.pop("game_id")
    flash(f"Game vs {game['opponent']} and its plays were deleted.", "success")
    return redirect(url_for("games"))


@app.route("/games/select/<int:game_id>", methods=["POST"])
def select_game(game_id):
    game = get_game_or_404(game_id)
    session["game_id"] = game_id
    flash(f"Now working on the game vs {game['opponent']}.", "success")
    # Go back to the page the coach was on (only allow pages inside this app).
    next_page = request.form.get("next", "")
    if not next_page.startswith("/") or next_page.startswith("//"):
        next_page = url_for("dashboard")
    return redirect(next_page)


# ================================================================ live play entry

def render_capture(form=None, errors=None, status=200):
    game = get_active_game()
    recent = database.get_recent_plays(game["id"], 12) if game else []
    form = form or {"quarter": session.get("last_quarter", "1")}
    return render_template(
        "capture.html", game=game, recent=recent, form=form, errors=errors or [],
        options=dropdown_options(), submission_id=uuid.uuid4().hex,
    ), status


@app.route("/capture")
def capture():
    return render_capture()


@app.route("/plays/add", methods=["POST"])
def add_play():
    game = get_active_game()
    if game is None:
        flash("Create a game before recording plays.", "error")
        return redirect(url_for("games"))

    # Duplicate protection: each form has a one time submission id.
    submission_id = request.form.get("submission_id", "")
    used = session.get("used_submissions", [])
    if submission_id and submission_id in used:
        flash("That play was already saved, so it was not added twice.", "error")
        return redirect(url_for("capture"))

    play, errors = validate_play(request.form)
    if errors:
        return render_capture(form=request.form, errors=errors, status=400)

    database.create_play(game["id"], play)
    session["used_submissions"] = (used + [submission_id])[-25:]
    session["last_quarter"] = play["quarter"]       # keep the quarter selected for the next play
    label = play["play_name"] or f"Band #{play['band_number']}"
    flash(f"Saved: {label} for {play['yards']} yards.", "success")
    # Redirect after POST so refreshing the page cannot submit the play again.
    return redirect(url_for("capture"))


@app.route("/plays/edit/<int:play_id>", methods=["GET", "POST"])
def edit_play(play_id):
    play = database.get_play(play_id)
    if play is None:
        abort(404, description="That play could not be found. It may have been deleted.")
    if request.method == "POST":
        new_values, errors = validate_play(request.form)
        if errors:
            # Show what the coach typed (not the old saved values) along with the errors.
            return render_template("edit_play.html", play={"id": play_id, **request.form.to_dict()},
                                   errors=errors, options=dropdown_options()), 400
        database.update_play(play_id, new_values)
        flash("Play updated. All statistics now reflect the change.", "success")
        return redirect(url_for("capture"))
    return render_template("edit_play.html", play=play, errors=[], options=dropdown_options())


@app.route("/plays/delete/<int:play_id>", methods=["POST"])
def delete_play(play_id):
    play = database.get_play(play_id)
    if play is None:
        abort(404, description="That play could not be found. It may have been deleted.")
    database.delete_play(play_id)
    flash("Play deleted.", "success")
    return redirect(url_for("capture"))


# ================================================================ tendencies

FILTER_KEYS = ["quarter", "down", "distance", "formation", "motion", "field_boundary", "play_type", "field_zone"]


@app.route("/tendencies")
def tendencies():
    scope = request.args.get("scope", "")
    if scope == "all":
        plays = database.get_plays()
        scope_game = None
    else:
        scope_game = database.get_game(int(scope)) if scope.isdigit() else get_active_game()
        if scope.isdigit() and scope_game is None:
            abort(404, description="That game could not be found.")
        plays = database.get_plays(scope_game["id"]) if scope_game else []

    filters = {key: request.args.get(key, "") for key in FILTER_KEYS}
    filtered = analytics.filter_plays(plays, filters)

    options = {
        "formations": sorted({p["formation"] for p in plays if p["formation"]}),
        "motions": sorted({p["motion"] for p in plays if p["motion"]}),
        "zones": analytics.FIELD_ZONES,
        "quarters": analytics.QUARTERS,
    }
    return render_template(
        "tendencies.html", scope=scope, scope_game=scope_game, filters=filters, options=options,
        total=len(plays), count=len(filtered),
        down_distance=analytics.down_distance_tendencies(filtered),
        formations=analytics.formation_tendencies(filtered),
        effectiveness=analytics.play_effectiveness(filtered),
        situations=analytics.situational_summary(filtered),
    )


# ================================================================ weather

@app.route("/weather")
def weather():
    query = session.get("weather_query")
    result, error = None, None
    if query:
        try:
            result = integrations.get_game_weather(query["location"], date.fromisoformat(query["date"]))
        except integrations.IntegrationError as err:
            error = str(err)
    game = get_active_game()
    default_query = query or ({"location": game["location"], "date": game["game_date"]} if game else
                              {"location": "", "date": date.today().isoformat()})
    return render_template("weather.html", result=result, error=error, query=default_query)


@app.route("/weather/lookup", methods=["POST"])
def weather_lookup():
    location = request.form.get("location", "").strip()
    raw_date = request.form.get("date", "").strip()
    if not location or len(location) > 80:
        flash("Enter a location of 80 characters or fewer, such as Auburn, AL.", "error")
        return redirect(url_for("weather"))
    try:
        game_date = date.fromisoformat(raw_date)
    except ValueError:
        flash("Enter a valid date.", "error")
        return redirect(url_for("weather"))
    # Save the search in the session, then redirect (Post/Redirect/Get pattern).
    session["weather_query"] = {"location": location, "date": game_date.isoformat()}
    return redirect(url_for("weather"))


# ================================================================ export and print

@app.route("/export/<int:game_id>")
def export_csv(game_id):
    game = get_game_or_404(game_id)
    csv_text = integrations.plays_to_csv(game, database.get_plays(game_id))
    safe_name = re.sub(r"[^A-Za-z0-9]+", "_", game["opponent"]).strip("_") or "game"
    filename = f"{game['game_date']}_{safe_name}_plays.csv"
    return Response(csv_text, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.route("/report/<int:game_id>")
def report(game_id):
    game = get_game_or_404(game_id)
    plays = database.get_plays(game_id)
    return render_template(
        "report.html", game=game, plays=plays, stats=analytics.dashboard_stats(plays),
        down_distance=analytics.down_distance_tendencies(plays),
        formations=analytics.formation_tendencies(plays),
        effectiveness=analytics.play_effectiveness(plays),
        situations=analytics.situational_summary(plays),
    )


# ================================================================ friendly errors

@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
def client_error(error):
    titles = {400: "Something was wrong with that request", 404: "Page not found", 405: "That action is not allowed"}
    return render_template("error.html", code=error.code, title=titles.get(error.code, "Error"),
                           message=error.description), error.code


@app.errorhandler(500)
def server_error(error):
    # Never show the stack trace to the user; it stays in the terminal for the developer.
    return render_template("error.html", code=500, title="Something went wrong",
                           message="The app hit an unexpected problem. Your saved data is safe. Please go back and try again."), 500


@app.template_filter("yard_label")
def yard_label(value):
    """Show -25 as 'Own 25' and 30 as 'Opp 30' (50 is midfield)."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return ""
    if value == 50:
        return "Midfield"
    return f"Own {abs(value)}" if value < 0 else f"Opp {value}"


if __name__ == "__main__":
    # Debug mode is OFF unless FLASK_DEBUG=1 is set, so users never see stack traces.
    debug_mode = os.environ.get("FLASK_DEBUG") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)
