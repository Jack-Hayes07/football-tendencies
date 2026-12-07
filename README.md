# Football Tendencies

A football analytics web app for coaching staffs. Coaches record offensive plays during a game, and the app calculates statistics, finds play calling tendencies, checks game day weather and exports the data.

Built with Python, Flask, SQLite and vanilla JavaScript for my Auburn University MIS final exam project.

> **Demonstration prototype.** This app runs locally and has no login. Before real coaching staffs could use it online, it would need user accounts, authentication and role based access. All sample data is fictional.

---

## Business Problem

Football coaches often track tendencies with handwritten notes, spreadsheets and hours of film review. During a game there is very little time to calculate stats or notice that a play call has become predictable. That information usually shows up days later, after the film is broken down by hand.

## Target Users

High school and college football coaching staffs: offensive coordinators, analysts and quality control coaches.

## Business Value

- Saves time by replacing hand tallies and spreadsheet formulas with automatic calculations
- Cuts down manual data entry with fast, tap friendly play entry built for game day
- Gives better game preparation with tendency reports by down, distance, formation and field position
- Supports better informed play calling with success rates, third down rates and explosive play counts
- Exports clean data to CSV for Excel or other analytics tools

---

## Features

| Page | What it does |
| --- | --- |
| **Dashboard** | 12 key stats (yards, run/pass split, touchdowns, turnovers, third down rate, success rate and more) plus charts for run vs pass, yards by quarter, most called plays, formation usage and average yards by play |
| **Games** | Create, open, switch, edit and delete games (deleting a game also deletes its plays after a confirmation) |
| **Live Play Entry** | Large buttons for in game entry. Wristband number only entry for fast drives, custom formations and plays, recent plays list with edit and delete, duplicate submission protection |
| **Tendencies** | Filters for game, quarter, down, distance, formation, motion, hash, run/pass and field position. Down and distance, formation, play effectiveness and situational reports, with the number of plays behind each number |
| **Game Weather** | Open-Meteo current, forecast or historical weather for a game location and date, plus coaching considerations |
| **Export and Print** | CSV download of every play and a print friendly summary that can be saved as a PDF |

### How the stats are defined

- **Successful play:** 1st down gains at least 50% of the distance, 2nd down 70%, 3rd and 4th down 100%. A touchdown is successful unless it is also a turnover. Turnovers are never successful.
- **Yardage totals and averages** leave out turnovers and plays marked "exclude yards" (penalties, kneel downs). Those plays still count as recorded plays.
- **Third down conversion** is a calculated rate based on yards gained, distance needed, touchdowns and turnovers.
- **Red zone efficiency** is the success rate of plays snapped at the opponent's 20 or closer. It is not drive scoring efficiency because the app does not track drives.
- **Explosive play:** a run of 10+ yards or a pass of 20+ yards.
- **Yard line convention:** negative numbers are the offense's own territory (-49 to -1), positive numbers are the opponent's territory (1 to 49) and 50 is midfield. Zero is invalid.

---

## Technologies

- Python 3, Flask and Jinja templates
- SQLite with Python's built in `sqlite3` library
- Custom CSS (no CSS framework) and vanilla JavaScript (no libraries)
- `requests` for outside API calls
- `python-dotenv` for environment variables
- Open-Meteo geocoding, forecast and historical weather APIs
- Python's built in `csv` library

## Project Architecture

The app follows an n-tier design.

| Tier | Files | Role |
| --- | --- | --- |
| Presentation | `templates/`, `static/css/style.css`, `static/js/main.js` | What the coach sees and clicks. JavaScript validates forms before they are sent |
| Application | `app.py`, `analytics.py`, `integrations.py` | Flask routes, server side validation, football calculations and outside service calls |
| Data | `database.py`, SQLite file | Saves and loads games and plays |

```
football-tendencies/
├── app.py               Flask routes, validation, security
├── database.py          SQLite tables and CRUD queries
├── analytics.py         Football statistics (business logic)
├── integrations.py      Open-Meteo weather and CSV export
├── seed_data.py         Loads fictional demo games
├── requirements.txt
├── .env.example         Variable names with placeholder values
├── .gitignore
├── templates/           Jinja pages (all extend base.html)
├── static/css/style.css
└── static/js/main.js
```

---

## Installation (Windows, PowerShell)

These steps assume Python 3.10 or newer and Git are installed. Run every command in a PowerShell terminal (VS Code: **Terminal > New Terminal**) from inside the `football-tendencies` folder.

**1. Create and activate a virtual environment**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell says running scripts is disabled, run this once and then try the activate command again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

You will see `(.venv)` at the start of the prompt when it is active.

**2. Install the packages**

```powershell
python -m pip install -r requirements.txt
```

**3. Create your .env file**

```powershell
Copy-Item .env.example .env
```

## Environment Variables

Open `.env` in VS Code and replace the placeholder:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | A long random string Flask uses to sign session cookies and protect forms |

Generate a secret key with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` is listed in `.gitignore`, so Git never uploads it. Never paste real secrets into any other file, including `.env.example`. The weather API does not need a key.

## Database Setup

Nothing to set up by hand. `database.init_db()` runs every time the app starts and creates `football_tendencies.db` with the `games` and `plays` tables if they do not exist. The database file is ignored by Git so real game data stays on your computer.

## Sample Data

Load three **fictional** demo games (40 to 60 plays each):

```powershell
python seed_data.py
```

Running it again does not duplicate the data. To reload it from scratch:

```powershell
python seed_data.py --reset
```

Demo games end in "(Demo)" and only `--reset` removes them. Games you create yourself are never touched.

## Running the App

```powershell
python app.py
```

Then open **http://localhost:5000** in a browser. Press `Ctrl + C` in the terminal to stop the server. Debug mode is off by default. To turn it on while developing: `$env:FLASK_DEBUG = "1"; python app.py`

---

## Using the App

1. **Games:** create a game with opponent, date, City, State and home or away. The new game becomes the active game. Switch games any time with the dropdown at the top.
2. **Live Play Entry:** tap the quarter, down and play type, then enter distance, yard line and yards. Enter a play name or a wristband number (either one is enough). Tap **Save Play**. The quarter stays selected, and the play name, formation, motion and band number clear for the next snap.
3. **Edit or delete** a play from the Recent Plays list.
4. **Dashboard:** every stat recalculates from the saved plays.
5. **Tendencies:** pick filters to see what the offense does in each situation. Rows with fewer than 5 plays are marked "small sample".
6. **Game Weather:** use the selected game's location and date, or enter any City, State and date.
7. **Export CSV** or **Print Summary** from the dashboard.

## Integrations

**Open-Meteo weather (third party API, no key).** `integrations.get_game_weather()` geocodes the location, then decides which endpoint to call:

| Game date | Endpoint | Shown as |
| --- | --- | --- |
| Today | Forecast API (current conditions) | Current Weather |
| Next 15 days | Forecast API (daily) | Forecast Weather |
| More than 5 days ago | Historical archive API | Historical Weather |
| Last few days | Forecast API (stored past days) | Historical Weather |
| More than 16 days ahead | No call | Friendly "not available yet" message |

Every request has a timeout and an HTTP status check, and failures show a friendly message.

**CSV export.** `integrations.plays_to_csv()` uses Python's `csv` library to build a file with every recorded play.

## Security Features

- Secrets load from environment variables with `python-dotenv`. No secrets in the code
- `.env` and the database file are ignored by Git; `.env.example` shows only placeholders
- All Open-Meteo calls run on the server. JavaScript never calls an outside API
- Every SQL query is parameterized (`?` placeholders) to prevent SQL injection
- All input is validated on the server, even though JavaScript checks it first
- Every form that changes data includes a CSRF token
- Jinja escapes all output automatically, so typed text cannot run as code
- Friendly 400, 404 and 500 pages; stack traces are never shown to users
- Debug mode is off unless `FLASK_DEBUG=1` is set
- Session cookies are HttpOnly and SameSite=Lax
- Post/Redirect/Get and one time submission IDs prevent duplicate plays

## Known Limitations

- No user accounts or role based access (required before a public deployment)
- Runs on the Flask development server, which is meant for local use
- Does not track drives, so red zone numbers are play success rates
- Weather forecasts reach about 16 days ahead; historical data lags a few days
- Weather lookups need an internet connection

## Future Improvements

- Coach logins with head coach, coordinator and analyst roles
- AI written scouting summaries built from the calculated tendencies
- Import plays from Hudl or other film exchange exports
- Drive tracking for true red zone and scoring efficiency
- Defensive tendency scouting for opponents
- Live sync between a press box tablet and the sideline
- Deployment to a cloud host with HTTPS and a production server

---

## GitHub Repository

This project lives in its own repository created only for the final exam: https://github.com/Jack-Hayes07/football-tendencies

To create a new repository for a project like this:

1. On GitHub, click **New repository**, name it, set it to **Public** and leave it empty (no README).
2. In PowerShell inside the project folder:

```powershell
git init
git branch -M main
git remote add origin https://github.com/<your-username>/<repo-name>.git
git add .
git status          # confirm .env and *.db are NOT listed
git commit -m "Initial commit"
git push -u origin main
```

Before submitting, check that `.env` is not in the repository or its history:

```powershell
git ls-files | Select-String ".env"
```

The only match should be `.env.example`.
