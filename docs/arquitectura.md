# Arquitectura

El proyecto separa la comunicación con el servidor, la representación del
juego y la toma de decisiones. Cada capa depende sólo de las de abajo.

```
main.py                        elige entre conectarse o reproducir un log
  │
  ├── client/                  websocket y protocolo, sin nada de Snake
  │     websocket_client.py    conectar, reconectar, (de)serializar JSON
  │     protocol.py            nombres de eventos y acciones
  │
  ├── bot/                     qué hacer con cada evento
  │     snake_bot.py           enruta eventos, responde, registra la partida
  │     matchmaking.py         de quién se aceptan desafíos
  │     tactics.py             elige QUÉ táctica manda este turno
  │     strategy.py            estrategias de un paso y utilidades compartidas
  │
  ├── game/                    el juego como matemática, sin red ni estado
  │     board.py               parseo del tablero, BFS, área alcanzable
  │     snake.py               dónde está cada serpiente
  │     state.py               vista tipada del payload de `your_turn`
  │     direction.py           las cuatro direcciones y sus desplazamientos
  │     safety.py              qué es seguro este turno (incl. celdas disputadas)
  │     crash.py               qué cuesta chocar, y qué se suelta al hacerlo
  │     bombs.py               alcance de las bombas y qué cuesta dispararlas
  │     shooting.py            el disparo: qué corta, qué deja y qué cuesta
  │     star.py                la estrella y los 50 turnos que compra
  │     bodies.py              orden cabeza-cola, y si ese orden es confiable
  │     search.py              búsqueda a tres plies + evaluación de posición
  │     analysis.py            qué TIPO de situación es este turno
  │     simulate.py            cuántos turnos se sobrevive desde una celda
  │     trap.py                ¿esta jugada nos encierra en un bolsillo?
  │
  ├── history/game_history.py  guarda cada partida en logs/
  ├── gui/                     ventanas Tkinter (opcional, degrada sin display)
  └── training/arena.py        servidor offline para medir cambios
```

## El recorrido de un turno

1. `WebSocketClient` recibe el JSON y llama al handler del bot.
2. `SnakeBot._on_your_turn` construye un `TurnState` y lo registra en el log.
3. Le pide a la estrategia una dirección. En vivo la estrategia es
   `TacticalStrategy`.
4. `TacticalStrategy` calcula un `GameAnalysis` (una vez por turno) y le
   pregunta a `StrategySelector` qué táctica corresponde.
5. La táctica devuelve una `Direction`.
6. `SnakeBot` registra la acción y la manda como `move`.

En `game_over` el historial escribe el archivo completo de la partida.

Todo lo de las etapas 4 y 5 está explicado en [algoritmo.md](algoritmo.md).

## Por qué está partido así

**`client` no sabe nada de Snake.** Sólo mueve JSON. Se puede probar el
protocolo sin tablero y se puede cambiar el juego sin tocar la conexión.

**`game` es puro y sin estado.** Todo recibe un tablero y devuelve un número o
un conjunto de celdas. No hay red, no hay archivos, no hay estado entre
turnos. Por eso se puede testear con tableros escritos a mano en un string, y
por eso la arena puede correr miles de partidas sin efectos secundarios.

**`bot` decide.** La decisión está partida en dos niveles a propósito:
`bot.strategy` tiene estrategias que rankean las cuatro direcciones con una
sola heurística, y `bot.tactics` arma la decisión como "primero qué situación
es, después qué jugada". Ese segundo nivel es el que corre en vivo.

**`SnakeBot` no conoce ninguna estrategia en particular.** Recibe una por
constructor, así que cambiar cómo juega el bot no toca nada del manejo de
eventos. Es también lo que permite que la arena enfrente estrategias entre sí.

## Piezas que conviene conocer

### `game.board.Board`

El tablero parseado más las dos operaciones que usa todo lo demás:

- `reachable_area(inicio, bloqueadas)` — cuántas celdas se alcanzan por
  inundación sin cruzar `bloqueadas` ni el borde.
- `distances_from(inicio, bloqueadas)` — distancia real (BFS) a cada celda
  alcanzable. Es lo que permite hablar de "está a 5 pasos" y no de distancia en
  línea recta, que se choca contra las paredes.

### `game.cube.CubeView`

Lo mismo para v11: los tres planos del payload convertidos en un solo mapa de
`(nivel, fila, columna)` a marcador. `TurnState.cube` lo trae cuando el tablero
es un cubo y vale `None` cuando es plano. La memoria entre turnos no está acá
sino en `game.cube_memory`, y la guarda la estrategia, una por partida.

### `game.safety.SafetyContext`

El punto de partida de cada decisión: nuestra serpiente, la del rival, las
celdas bloqueadas y las **celdas disputadas** (las que la cabeza rival puede
ocupar en su próxima jugada).

- `safe_moves` — las direcciones que no matan en el paso inmediato.
- `space_after(d)` — cuánto espacio queda tras jugar `d`, contando las celdas
  disputadas como paredes. Ésta es la medida que importa; la versión optimista
  está disponible con `contested=False`.
- `uncontested_moves` — las jugadas seguras que además dejan lugar para todo
  nuestro cuerpo después de que el rival responda.
- `multiplier` / `their_multiplier` — los multiplicadores de v4, tal cual
  llegan del payload. Son lo único del estado que no se lee del tablero, así
  que viajan acá para que `game.search` no tenga que ir a buscar el
  `TurnState`.

### `game.analysis.GameAnalysis`

Un resumen de la situación, no una jugada. Los campos son exactamente los que
el selector necesita para ramificar:

| Campo | Significa |
| --- | --- |
| `immediate_danger` | Ni la mejor jugada aguanta más de 1 turno |
| `i_am_trappable` | Podemos quedar encerrados dentro del horizonte de 5 turnos |
| `opponent_trappable` | Al rival le quedan menos de 12 celdas |
| `attack_opportunity_score` | Qué fracción del espacio rival cortaría nuestra mejor jugada (0-1) |
| `can_reach_food` | Hay comida alcanzable |
| `food_race_winnable` | Llegamos primero a *alguna* de las comidas alcanzables |
| `food_opportunity_score` | Cercanía de la mejor comida + bonus si ganamos la carrera |
| `my_reachable_space` / `opponent_reachable_space` | Celdas alcanzables por cada uno |
| `board_crowded` | Nuestro espacio bajó del 35% de las celdas libres |

La regla al extenderlo: si una táctica necesita una distinción nueva, se
agrega un campo acá, no se recalcula el tablero dentro de `bot.tactics`.
