# Snake Bot Challenge

[![tests](https://github.com/checorazza/snakebot/actions/workflows/tests.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/tests.yml)
[![lint](https://github.com/checorazza/snakebot/actions/workflows/lint.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/lint.yml)
[![complexity](https://github.com/checorazza/snakebot/actions/workflows/complexity.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/complexity.yml)
[![coverage](https://raw.githubusercontent.com/checorazza/snakebot/python-coverage-comment-action-data/badge.svg)](https://github.com/checorazza/snakebot/tree/python-coverage-comment-action-data)

A competitive **1v1 Snake** bot for [The Code Challenge](https://codechallenge.com.ar),
written in Python. [Leer en español](README.md).

The bot connects to the server over WebSocket, accepts challenges and plays full matches
unattended. Each turn it parses the board, works out what kind of situation it is in,
simulates its own moves and the opponent's replies, and picks the best expected outcome.

![A match in the replay viewer: both snakes, numbered food, multipliers, the wall and bombs](docs/img/partida.svg)

## How it decides

Heading for the food is not enough: a good move maximizes expected points without running
out of room. Each decision goes through three stages:

1. **Analysis** (`game/analysis.py`): reads the situation. Is there immediate danger? Can
   the opponent be trapped? Who reaches the food first?
2. **Tactic** (`bot/tactics.py`): picks a priority in a fixed order: escape, attack, eat,
   survive or gain territory.
3. **Search** (`game/search.py`): simulates our move, the opponent's reply and our
   follow-up, then keeps going deeper while time allows.

Since rules **v11** the game is played in a 20×20×20 cube of which only three planes are
visible. There `bot/cube_strategy.py` decides: it remembers what it has already seen and
prices each of the six directions.

![The three planes the bot receives in the v11 cube](docs/img/cubo.svg)

The bot also handles these game rules:

| Rule | What the bot does |
| --- | --- |
| Food numbered 1 to 9 | Simulates the race for the next five digits |
| `X` multipliers | Values them by the food still left to play for |
| Shrinking walls | Works out how long each cell will last |
| Crashes | Avoids them for what they cost: score and tail |
| Proximity bombs | Steers around the blast zone |
| Shooting | Fires only when the expected gain beats the cost |
| Star | Races for it when it can get there first |
| 3D cube | Remembers what is out of sight and avoids ground that may hide bombs |

## Requirements

- **Python 3.9** or later
- Tkinter, for the graphical interface only
- A **bot token** from [codechallenge.com.ar](https://codechallenge.com.ar)

## Installation

```bash
git clone https://github.com/checorazza/snakebot
cd snakebot
cp .env.example .env
```

Then replace the sample values in `.env` and delete the lines you don't use:

| Variable | Required | Description |
| --- | --- | --- |
| `BOT_TOKEN` | yes | Bot token. Can also be passed as an argument |
| `OUR_USERNAMES` | no | Your own bot names, comma-separated, used to sort wins from losses |
| `CHALLENGE_ALLOWLIST` | no | If set, only these opponents' challenges are accepted |
| `CHALLENGE_BLOCKLIST` | no | Opponents whose challenges are never accepted |
| `SESSION_ID` | no | Session cookie, for the challenge launcher only |
| `MY_BOT_NAME` | no | Your bot that sends the challenges |
| `TARGET_BOT_NAME` | no | The bot to challenge |

`.env` and `logs/` are in `.gitignore`, so the token and saved matches stay out of the
repository.

## Usage

| Command | What it does |
| --- | --- |
| `bash start.sh` | Installs dependencies and opens the home screen |
| `python view_log.py` | Replays a saved match turn by turn |
| `bash lanzar_desafios.sh` | Sends a short batch of challenges using the names in `.env` |

Without a display, the bot connects right away and shows the score in the terminal.

![The replay viewer near the end of a match](docs/img/replay-estrellas.svg)

## Measuring changes

`training/arena.py` reproduces the server's rules offline and plays two strategies against
each other:

```bash
python -m training.arena tactical greedy --games 200 --fixed-depth
python -m training.cube_arena cube amnesiac --games 20
```

The second one uses the cube rules. With `--fixed-depth`, the same seed always replays the same match.

## Development

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover
flake8 .
xenon --max-absolute A --max-modules A --max-average A -i ".venv,__pycache__" .
```

CI runs the tests on Python 3.9 and 3.12, requires grade A cyclomatic complexity for every
function and at least 90% coverage.

The in-depth documentation, in Spanish, lives in [`docs/`](docs/README.md).
