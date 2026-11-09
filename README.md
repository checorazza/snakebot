# Snake Bot Challenge

[![tests](https://github.com/checorazza/snakebot/actions/workflows/tests.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/tests.yml)
[![lint](https://github.com/checorazza/snakebot/actions/workflows/lint.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/lint.yml)
[![complexity](https://github.com/checorazza/snakebot/actions/workflows/complexity.yml/badge.svg)](https://github.com/checorazza/snakebot/actions/workflows/complexity.yml)
[![coverage](https://raw.githubusercontent.com/checorazza/snakebot/python-coverage-comment-action-data/badge.svg)](https://github.com/checorazza/snakebot/tree/python-coverage-comment-action-data)

Bot competitivo de **Snake 1v1** para [The Code Challenge](https://codechallenge.com.ar),
en Python. [Read this in English](README.en.md).

El bot se conecta por WebSocket al servidor, acepta desafíos y juega partidas completas
sin asistencia. En cada turno interpreta el tablero, identifica qué tipo de situación es,
simula sus jugadas y las respuestas del rival, y elige la de mejor resultado esperado.

![Una partida en el reproductor: las dos serpientes, la comida numerada, los multiplicadores, la pared y las bombas](docs/img/partida.svg)

## Cómo decide

Acercarse a la comida no alcanza: una buena jugada maximiza los puntos esperados sin
quedarse sin salida. La decisión de cada turno pasa por tres etapas:

1. **Análisis** (`game/analysis.py`): resume la situación. ¿Hay peligro inmediato? ¿Se
   puede encerrar al rival? ¿Quién llega primero a la comida?
2. **Táctica** (`bot/tactics.py`): elige una prioridad en orden fijo: escapar, atacar,
   comer, sobrevivir o ganar territorio.
3. **Búsqueda** (`game/search.py`): simula la jugada propia, la respuesta del rival y la
   continuación, y sigue profundizando mientras alcance el tiempo.

Desde las reglas **v11** se juega en un cubo de 20×20×20 del que solo se ven tres planos.
Ahí decide `bot/cube_strategy.py`, que recuerda lo que ya vio y calcula cuánto conviene
cada una de las seis direcciones.

![Los tres planos que recibe el bot en el cubo de v11](docs/img/cubo.svg)

El bot también contempla estas reglas del juego:

| Regla | Qué hace el bot |
| --- | --- |
| Comida numerada del 1 al 9 | Simula la carrera por los próximos cinco dígitos |
| Multiplicadores `X` | Los valora según la comida que queda por jugar |
| Paredes que se achican | Calcula cuánto va a durar cada celda |
| Choques | Los evita por lo que cuestan: puntaje y cola |
| Bombas de proximidad | Rodea la zona de explosión |
| Disparos | Dispara solo si la ganancia esperada supera el costo |
| Estrella | Corre por ella cuando puede llegar primero |
| Cubo 3D | Recuerda lo que quedó fuera de vista y evita zonas donde puede haber bombas |

El detalle está en [El algoritmo](docs/algoritmo.md).

## Requisitos

- **Python 3.9** o superior
- Tkinter, solo para la interfaz gráfica
- Un **token de bot** de [codechallenge.com.ar](https://codechallenge.com.ar)

## Instalación

```bash
git clone https://github.com/checorazza/snakebot
cd snakebot
cp .env.example .env
```

Después hay que reemplazar los valores de ejemplo de `.env` y borrar las líneas que no se
usen:

| Variable | Obligatoria | Qué es |
| --- | --- | --- |
| `BOT_TOKEN` | sí | Token del bot. También se puede pasar como argumento |
| `OUR_USERNAMES` | no | Nombres propios, separados por coma, para clasificar victorias y derrotas |
| `CHALLENGE_ALLOWLIST` | no | Si tiene nombres, solo se aceptan desafíos de esos rivales |
| `CHALLENGE_BLOCKLIST` | no | Rivales cuyos desafíos no se aceptan |
| `SESSION_ID` | no | Cookie de sesión, solo para el lanzador de desafíos |
| `MY_BOT_NAME` | no | Bot propio que lanza los desafíos |
| `TARGET_BOT_NAME` | no | Bot al que se desafía |

`.env` y `logs/` están en `.gitignore`: el token y las partidas no se suben al repositorio.

## Uso

```bash
bash start.sh
```

El script crea el entorno virtual, instala las dependencias y abre la pantalla de inicio,
donde se puede conectar el bot, reproducir una partida o borrar los logs. Sin entorno
gráfico, el bot se conecta directamente y muestra el marcador en la terminal.

### Reproducir una partida

```bash
python view_log.py
```

Muestra las partidas guardadas en `logs/` y permite recorrerlas turno por turno con los
botones o las flechas del teclado.

![El reproductor cerca del final de una partida](docs/img/replay-estrellas.svg)

### Lanzar desafíos

```bash
bash lanzar_desafios.sh
```

Crea una tanda corta de desafíos, con una pausa entre cada uno, usando los nombres
definidos en `.env`.

## Medir los cambios

`training/arena.py` replica las reglas del servidor sin conexión y enfrenta dos
estrategias:

```bash
python -m training.arena tactical greedy --games 200 --fixed-depth
python -m training.cube_arena cube amnesiac --games 20
```

La segunda usa las reglas del cubo. Con `--fixed-depth`, una misma semilla repite siempre la misma partida. La guía de
[Entrenamiento y medición](docs/entrenamiento.md) explica cómo comparar versiones sin
confundir una racha con una mejora.

## Estructura

```
bot/        tácticas, estrategias y manejo de eventos
client/     conexión WebSocket y protocolo
game/       reglas, análisis y búsqueda, sin red ni archivos
gui/        ventanas de Tkinter y marcador de terminal
history/    guardado de partidas
training/   arena local y rivales de prueba
tests/      tests unitarios
docs/       documentación
```

## Desarrollo

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover
flake8 .
xenon --max-absolute A --max-modules A --max-average A -i ".venv,__pycache__" .
```

CI corre los tests en Python 3.9 y 3.12, exige complejidad ciclomática de grado A en todas
las funciones y una cobertura mínima del 90%.

## Documentación

- [Reglas del juego y protocolo](docs/reglas-del-juego.md)
- [Arquitectura](docs/arquitectura.md)
- [El algoritmo](docs/algoritmo.md)
- [Entrenamiento y medición](docs/entrenamiento.md)
- [Desarrollo](docs/desarrollo.md)
