# Reglas del juego y protocolo

La documentación del challenge describe el protocolo websocket pero no detalla
la variante de Snake. Todo lo que sigue se reconstruyó leyendo los logs de
partidas reales guardados en `logs/`, y está replicado en
[`training/arena.py`](../training/arena.py), que sirve de especificación
ejecutable.

## El tablero

Llega como texto en el campo `board` de cada evento `your_turn`:

```
|               |
|aaA            |
|               |
|        *      |
|  *            |
|               |
|               |
|               |
|               |
|               |
|               |
|               |
|               |
|   *        Bbb|
|               |
```

- 15 filas por 15 columnas, cada fila envuelta en `|`.
- `' '` celda vacía, `'*'` comida.
- `'A'`/`'B'` son las cabezas, `'a'`/`'b'` los cuerpos. El campo `side` del
  evento dice cuál de las dos letras es la nuestra.
- Siempre hay **exactamente 3 comidas** en el tablero. La que se come
  reaparece en el mismo turno en una celda libre al azar, así que el total
  nunca cambia.

El parseo vive en [`game/board.py`](../game/board.py) y la ubicación de cada
serpiente en [`game/snake.py`](../game/snake.py).

## Posiciones iniciales

Ambas serpientes empiezan con 3 celdas, simétricas respecto del centro:

- **A** en la fila 1, cabeza en la columna 2, mirando a la derecha.
- **B** en la fila 13, cabeza en la columna 12, mirando a la izquierda.

## Los turnos son alternados, no simultáneos

Esto es lo más importante de toda la página y condiciona buena parte del
algoritmo.

`remaining_moves` arranca en 300 y baja de a **uno por jugada**, no por ronda:
A juega en 300, B en 299, A en 298, y así hasta agotarlo. Cada lado hace 150
movimientos.

La consecuencia práctica: **el rival siempre responde a nuestra jugada antes de
que volvamos a mover**. Cualquier celda pegada a su cabeza es suya en cuanto
nosotros nos comprometemos. De ahí sale el concepto de *celdas disputadas* en
[`game/safety.py`](../game/safety.py), y de ahí salieron la mayoría de las
muertes que se analizaron en los logs.

## La cola y el crecimiento

La cola avanza en cada movimiento: la serpiente libera su última celda al
mismo tiempo que la cabeza ocupa una nueva. El largo sólo sube, y sólo al
comer: en el turno que come conserva la celda de la cola. El largo es siempre
`3 + comidas comidas`.

Dos consecuencias:

- Una región con al menos tantas celdas libres como largo tiene la serpiente
  se puede recorrer en círculo indefinidamente.
- Una región más chica que el cuerpo no se puede volver a abandonar, sin
  importar cómo se enrosque. Eso es una muerte diferida, y así la puntúa
  `game.search`.

Saber *qué* celda es la cola es más difícil de lo que parece; ver
[`game/bodies.py`](../game/bodies.py) y la sección correspondiente de
[algoritmo.md](algoritmo.md).

## Puntaje

| Evento | Puntos |
| --- | --- |
| Sobrevivir un turno | +1 |
| Comer | +100 |
| Morir | −500 para quien muere |
| Que muera el rival | +1000 para quien sobrevive |

Morir mueve el marcador **1500 puntos**, o sea quince comidas. Una partida
completa reparte como mucho 150 puntos por supervivencia, así que el resultado
lo definen la comida y las muertes, en ese orden de frecuencia y en el orden
inverso de peso.

Gana quien tenga más puntos cuando `remaining_moves` llega a 0, o el
sobreviviente si el otro muere antes.

## Muerte

Una jugada es fatal si la cabeza termina fuera del tablero o sobre una celda
ocupada por cualquiera de las dos serpientes.

Queda una duda abierta: **no sabemos si el servidor permite seguir la propia
cola**, es decir mover la cabeza a la celda que la cola libera en ese mismo
turno. En 17.861 oportunidades registradas en los logs no lo hizo ninguna
serpiente, lo que sólo prueba que ningún bot del campeonato lo intenta. Tanto
`game.search` como `training.arena` tratan la cola como pared, que es la
lectura conservadora: en el peor caso perdemos una jugada legal en un lugar
apretado, en vez de descubrir por las malas que era un muro.

## Protocolo websocket

Conexión: `wss://server.codechallenge.net.ar/ws?token=<BOT_TOKEN>`.

Todos los mensajes son JSON. Del servidor llega `{"event": ..., "data": ...}`
y del bot sale `{"action": ..., "data": ...}`. Las constantes están en
[`client/protocol.py`](../client/protocol.py) y el manejo de conexión y
reconexión en [`client/websocket_client.py`](../client/websocket_client.py).

### Eventos que recibimos

| Evento | Qué hace el bot |
| --- | --- |
| `challenge` | Responde `accept_challenge` con el `challenge_id`, si el rival pasa el filtro |
| `your_turn` | Elige dirección y responde `move` |
| `game_over` | Cierra el log de la partida y lo escribe a disco |
| `error` | Lo registra como warning |
| `list_users` | Nada: es informativo y no hay a qué reaccionar |

### Acciones que enviamos

| Acción | Datos |
| --- | --- |
| `accept_challenge` | `challenge_id` |
| `move` | `game_id`, `turn_token`, `direction` |
| `challenge` | `opponent`, `game` |

`direction` es una de `up`, `down`, `left`, `right`.

**No existe una acción para rechazar un desafío.** Lo único que se puede
hacer es no responder: el rival ve que expira. Por eso el filtro de
[`bot/matchmaking.py`](../bot/matchmaking.py) “rechaza” quedándose callado.

El `turn_token` de cada `your_turn` hay que devolverlo tal cual en el `move`
de ese turno.

### Ejemplo de un turno

```json
< {"event": "your_turn", "data": {"board": "...", "remaining_moves": 299,
   "rows": 15, "cols": 15, "side": "B", "player_1": "rival", "score_1": 1,
   "player_2": "mibot", "score_2": 0,
   "turn_token": "e63bf5fe-...", "game_id": "0b01ef4e-..."}}

> {"action": "move", "data": {"game_id": "0b01ef4e-...",
   "turn_token": "e63bf5fe-...", "direction": "left"}}
```

`game.state.TurnState` es la vista tipada de ese `data`.
