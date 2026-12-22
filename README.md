# Repository Coverage

[Full report](https://htmlpreview.github.io/?https://github.com/checorazza/snakebot/blob/python-coverage-comment-action-data/htmlcov/index.html)

| Name                        |    Stmts |     Miss |     Cover |   Missing |
|---------------------------- | -------: | -------: | --------: | --------: |
| bot/\_\_init\_\_.py         |        0 |        0 |    100.0% |           |
| bot/cube\_strategy.py       |      243 |        5 |     97.9% |99-100, 205-207 |
| bot/matchmaking.py          |       40 |        0 |    100.0% |           |
| bot/snake\_bot.py           |       52 |        0 |    100.0% |           |
| bot/strategy.py             |      124 |        0 |    100.0% |           |
| bot/tactics.py              |      167 |        4 |     97.6% |374, 397, 466, 469 |
| client/\_\_init\_\_.py      |        0 |        0 |    100.0% |           |
| client/protocol.py          |       12 |        0 |    100.0% |           |
| client/websocket\_client.py |       51 |        0 |    100.0% |           |
| config.py                   |       29 |        0 |    100.0% |           |
| game/\_\_init\_\_.py        |        0 |        0 |    100.0% |           |
| game/analysis.py            |       85 |        0 |    100.0% |           |
| game/board.py               |      103 |        0 |    100.0% |           |
| game/bodies.py              |       35 |        0 |    100.0% |           |
| game/bombs.py               |       25 |        0 |    100.0% |           |
| game/chain.py               |      128 |        0 |    100.0% |           |
| game/crash.py               |       51 |        2 |     96.1% |  114, 118 |
| game/cube.py                |       64 |        0 |    100.0% |           |
| game/cube\_memory.py        |      132 |        0 |    100.0% |           |
| game/cube\_paths.py         |       50 |        0 |    100.0% |           |
| game/direction.py           |       15 |        0 |    100.0% |           |
| game/hesitation.py          |       47 |        0 |    100.0% |           |
| game/safety.py              |       92 |        2 |     97.8% |   90, 186 |
| game/search.py              |      349 |        9 |     97.4% |402, 500, 666, 695-699, 972-974, 1061 |
| game/sequence.py            |       31 |        0 |    100.0% |           |
| game/shooting.py            |       43 |        0 |    100.0% |           |
| game/simulate.py            |       21 |        0 |    100.0% |           |
| game/snake.py               |       25 |        0 |    100.0% |           |
| game/star.py                |       28 |        0 |    100.0% |           |
| game/state.py               |       64 |        0 |    100.0% |           |
| game/trap.py                |        5 |        0 |    100.0% |           |
| game/walls.py               |       27 |        0 |    100.0% |           |
| gui/\_\_init\_\_.py         |        0 |        0 |    100.0% |           |
| gui/replay\_data.py         |       22 |        0 |    100.0% |           |
| gui/scoreboard.py           |       56 |        0 |    100.0% |           |
| gui/status.py               |       40 |        0 |    100.0% |           |
| history/\_\_init\_\_.py     |        0 |        0 |    100.0% |           |
| history/game\_history.py    |       51 |        0 |    100.0% |           |
| training/\_\_init\_\_.py    |        0 |        0 |    100.0% |           |
| training/arena.py           |      403 |       10 |     97.5% |337, 363-364, 483, 523, 569-572, 835 |
| training/camper.py          |       78 |       25 |     67.9% |55, 58, 89, 98, 120, 123-132, 135-137, 145-149, 155, 160 |
| training/cube\_arena.py     |      142 |        0 |    100.0% |           |
| training/cube\_rivals.py    |       55 |        0 |    100.0% |           |
| training/tuning.py          |       16 |        0 |    100.0% |           |
| **TOTAL**                   | **3001** |   **57** | **98.1%** |           |


## Setup coverage badge

Below are examples of the badges you can use in your main branch `README` file.

### Direct image

[![Coverage badge](https://raw.githubusercontent.com/checorazza/snakebot/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/checorazza/snakebot/blob/python-coverage-comment-action-data/htmlcov/index.html)

This is the one to use if your repository is private or if you don't want to customize anything.

### [Shields.io](https://shields.io) Json Endpoint

[![Coverage badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/checorazza/snakebot/python-coverage-comment-action-data/endpoint.json)](https://htmlpreview.github.io/?https://github.com/checorazza/snakebot/blob/python-coverage-comment-action-data/htmlcov/index.html)

Using this one will allow you to [customize](https://shields.io/endpoint) the look of your badge.
It won't work with private repositories. It won't be refreshed more than once per five minutes.

### [Shields.io](https://shields.io) Dynamic Badge

[![Coverage badge](https://img.shields.io/badge/dynamic/json?color=brightgreen&label=coverage&query=%24.message&url=https%3A%2F%2Fraw.githubusercontent.com%2Fchecorazza%2Fsnakebot%2Fpython-coverage-comment-action-data%2Fendpoint.json)](https://htmlpreview.github.io/?https://github.com/checorazza/snakebot/blob/python-coverage-comment-action-data/htmlcov/index.html)

This one will always be the same color. It won't work for private repos. I'm not even sure why we included it.

## What is that?

This branch is part of the
[python-coverage-comment-action](https://github.com/marketplace/actions/python-coverage-comment)
GitHub Action. All the files in this branch are automatically generated and may be
overwritten at any moment.