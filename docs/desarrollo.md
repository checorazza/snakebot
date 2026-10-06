# Desarrollo

## Puesta en marcha

```bash
git clone https://github.com/checorazza/snakebot
cd snakebot
cp .env.example .env      # y completar el token
source start.sh
```

`start.sh` crea el entorno virtual si no existe, instala dependencias y
levanta `main.py`. También se puede pasar el token como argumento:

```bash
source start.sh <BOT_TOKEN>
```

### Variables de entorno

| Variable | Para qué |
| --- | --- |
| `BOT_TOKEN` | Token del bot. Alternativa: pasarlo como argumento |
| `OUR_USERNAMES` | Nombres propios, separados por coma, para separar victorias de derrotas en `logs/` |
| `SESSION_ID` | Cookie de sesión, sólo para `lanzar_desafios.py` |
| `MY_BOT_NAME` | Bot propio que lanza los desafíos, sólo para `lanzar_desafios.py` |
| `TARGET_BOT_NAME` | Bot rival a desafiar, sólo para `lanzar_desafios.py` |
| `CHALLENGE_ALLOWLIST` | Si tiene algo, el bot **sólo** acepta desafíos de esos rivales |
| `CHALLENGE_BLOCKLIST` | Rivales cuyos desafíos nunca se aceptan |

Las tres primeras las lee [`config.py`](../config.py); las dos del filtro de
desafíos, [`bot/matchmaking.py`](../bot/matchmaking.py).

### Al arrancar

`main.py` abre una pantalla inicial para elegir entre conectarse o reproducir
un log guardado. Si no hay display disponible, se conecta directamente en modo
headless. La GUI es opcional en todos lados: si Tkinter falla, el bot sigue
jugando.

Dos casillas acompañan al botón de conectar, y las respuestas viajan como un
`LaunchOptions` ([`config.py`](../config.py)) hasta `main._connect`:

- **Show live game window** — abrir o no la ventana del tablero en vivo.
- **End the match on a 1500-point lead** — si el bot cobra una ventaja ganada
  muriéndose a propósito ([Cerrar la partida](algoritmo.md#cerrar-la-partida))
  o juega cada partida hasta la última jugada. Las dos formas son formas de
  jugar de verdad, no una un modo de depuración: con la casilla puesta el bot
  gana por poco y seguro, sin ella gana por mucho y arriesgando más. Contra
  `greedy`, 8 partidas: 100% y +916 de margen con 2,9 mordidas puesta, 100% y
  **+13.378** con 9,9 mordidas sin ella.

Las dos arrancan marcadas, que es lo que recibe también una corrida sin
display, donde no hay casilla que leer. `main` deja dicho en el log de qué lado
quedó el cierre en cada arranque: un bot que se mete en su propio cuerpo en
cuanto va 1500 arriba se parece demasiado a un bot roto como para no avisarlo.

## Correr las comprobaciones

Las mismas cuatro que corre CI, en el orden en que conviene correrlas:

```bash
python -m unittest discover
```

```bash
flake8 .
```

```bash
xenon --max-absolute A --max-modules A --max-average A -i ".venv,__pycache__" .
```

```bash
coverage run -m unittest discover -s tests && coverage report --fail-under=90
```

Las herramientas de desarrollo se instalan aparte:

```bash
pip install -r requirements-dev.txt
```

## Lo que exige CI

Cuatro workflows en `.github/workflows/`, todos sobre `push` a `main` y sobre
cada pull request.

| Workflow | Comando | Regla |
| --- | --- | --- |
| `tests` | `python -m unittest discover -v` | Corre en Python **3.9 y 3.12** |
| `lint` | `flake8 .` | Línea máxima 120 (ver `setup.cfg`) |
| `complexity` | `xenon --max-absolute A --max-modules A --max-average A` | **Toda** función en grado A (complejidad ciclomática ≤ 5) |
| `coverage` | `coverage report --fail-under=90` | Mínimo 90%; hoy está en 100% |

Tres detalles que se pasan por alto fácil:

- **`flake8 .` y `xenon … .` corren desde la raíz**, así que alcanzan archivos
  fuera de los paquetes principales — `lanzar_desafios.py` incluido. Correr el lint sólo
  sobre `game/` y `bot/` da un falso verde.
- **`unittest discover` sin `-s tests`** en el workflow de tests: descubre
  desde la raíz.
- **Python 3.9.** Es el que más sorprende. Ver abajo.

### Compatibilidad con 3.9

El código usa anotaciones tipo `Body | None`, que en 3.9 no se pueden evaluar
en tiempo de ejecución. Funcionan igual porque cada módulo que las usa empieza
con:

```python
from __future__ import annotations
```

Eso convierte todas las anotaciones en strings, así que nunca se evalúan. Al
agregar un módulo nuevo con anotaciones de unión, **hay que incluir ese
import**.

Lo que sí se evalúa y hay que evitar:

- Alias de tipo a nivel de módulo o clase con `|`
  (`Algo = int | None` rompe en 3.9).
- `isinstance(x, int | str)`.
- Sintaxis de 3.10+: `match`/`case`, `except*`, `zip(..., strict=True)`,
  `@dataclass(slots=True)` o `kw_only=`.

Sí funcionan en 3.9 los genéricos de builtins (`list[str]`, `tuple[int, int]`,
`dict[str, int]`), que el proyecto usa en todos lados.

Si no hay un 3.9 instalado para probar, se puede verificar la gramática:

```python
import ast
ast.parse(open("game/search.py").read(), feature_version=(3, 9))
```

## Convenciones del código

**Grado A de complejidad en todo.** Es el límite más restrictivo del proyecto
y empuja a funciones cortas con un solo trabajo. Cuando xenon rechaza algo, la
salida es extraer un helper con nombre, no encadenar condiciones.

**Los docstrings explican el porqué, no el qué.** El estilo del repositorio es
dejar registrada la razón de cada decisión: qué se probó antes, qué medición
la respalda, qué falla concreta la motivó. Los números van con su tamaño de
muestra.

**`game/` se mantiene puro.** Sin red, sin archivos, sin estado entre turnos.
Es lo que permite testear con tableros escritos a mano y correr miles de
partidas simuladas.

**Los tests usan tableros literales.** Se escriben como strings, que se leen
mucho mejor que armar objetos:

```python
rows = [_row(""), _row(" A  *"), _row("")]
```

Varios tests son regresiones de partidas reales perdidas, con el id de la
partida en el docstring. Si uno de ésos se rompe, el bot volvió a un error que
ya costó una partida.

## Estructura de archivos

```
bot/          decisión: enrutado de eventos, tácticas, estrategias
              matchmaking.py filtra de quién se aceptan desafíos
client/       websocket y constantes del protocolo
game/         el juego como matemática pura
gui/          ventanas Tkinter, opcionales
history/      guardado de partidas
training/     arena offline para medir cambios
tests/        suite completa
docs/         esta documentación
main.py       punto de entrada
view_log.py   reproductor de partidas guardadas
lanzar_desafios.py  script para generar desafíos desde la web del challenge
```
