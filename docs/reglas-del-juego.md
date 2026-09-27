# Reglas del juego y protocolo

La documentación del challenge describe el protocolo websocket y, desde la
versión **v4** de las reglas (vigente desde el 16/09/2026), también el puntaje.
El resto —la geometría del tablero, el orden de los turnos, qué mata— se
reconstruyó leyendo los logs de partidas reales guardados en `logs/`. Todo está
replicado en [`training/arena.py`](../training/arena.py), que sirve de
especificación ejecutable: si esta página y el arena no coinciden, el arena
manda, porque es lo que se testea.

## El tablero

Llega como texto en el campo `board` de cada evento `your_turn`:

```
|               |
|aaA         3  |
|               |
|        5      |
|  1        X   |
|               |
|          4    |
|               |
|   X           |
|               |
|      2        |
|               |
|               |
|            Bbb|
|               |
```

- Cada fila envuelta en `|`. **El tamaño se sortea por partida**: cada lado
  entre 12 y 20, y no necesariamente cuadrado (`15x18` es tan válido como
  `15x15`). Nada en el código asume una medida fija.
- `' '` celda vacía.
- `'1'`..`'9'` comida. **Siempre hay exactamente 5 dígitos**, y no cualquiera
  cinco: ver [el ciclo de dígitos](#el-ciclo-de-dígitos) más abajo.
- `'X'` un *pickup* de multiplicador. **Siempre hay exactamente 2.**
- `'A'`/`'B'` son las cabezas, `'a'`/`'b'` los cuerpos. El campo `side` del
  evento dice cuál de las dos letras es la nuestra.

Lo que se come reaparece en el mismo turno en una celda libre al azar, así que
esos dos totales nunca cambian.

El servidor además declara la medida en el campo `board_size` de cada
`your_turn`, como `"15x18"` (filas por columnas). Conviene usarla y no sólo
medir el string: una celda vacía es un espacio, así que una fila a la que le
recorten los espacios finales achicaría el tablero en silencio y toda
coordenada pasada el recorte quedaría mal. Con la medida declarada, las filas
se rellenan de vuelta.

Los payloads más viejos —todos los de `logs/`— traían lo mismo como dos
enteros `rows`/`cols`. Se leen los dos formatos, así que las partidas
guardadas se siguen reproduciendo.

El parseo vive en [`game/board.py`](../game/board.py), la lectura del payload
en [`game/state.py`](../game/state.py) y la ubicación de cada serpiente en
[`game/snake.py`](../game/snake.py).

## El ciclo de dígitos

Las cinco comidas del tablero son siempre cinco valores **consecutivos**
contando 1..9 y dando la vuelta de 9 a 1: `12345`, `45678`, `89123`. De los
cinco **sólo se puede comer uno**: el que arranca la corrida. En el tablero de
arriba la ventana es `12345`, así que el dígito servido es el `1`.

- Comerlo paga y corre la ventana un lugar: aparece el dígito que sigue al
  último y desaparece el comido. Después de comer el `1`, la ventana es
  `23456` y el dígito servido pasa a ser el `2`.
- **El ciclo es uno solo y es compartido.** Las dos serpientes corren por el
  mismo dígito, y el que lo come corre la ventana para los dos. No existe acá
  una comida que le interese a un solo lado: toda comida está disputada por
  definición.
- Comer cualquiera de los otros cuatro cuesta −500 y **no** mueve el ciclo. La
  pieza tampoco se consume: el mismo valor reaparece en otro lado.
- Toda partida registrada abre en el `1`.

Como el tablero siempre tiene los próximos cinco dígitos que vamos a necesitar,
en orden, nunca hay una posición trabada: es una carrera pura. El parseo y el
puntaje están en [`game/sequence.py`](../game/sequence.py).

## El multiplicador

Los dos `X` del tablero son otra cosa completamente distinta de la comida.
Comer uno:

- paga **50 puntos fijos**, sin importar nada más;
- **no hace crecer** a la serpiente;
- sube un escalón el multiplicador **de quien lo comió** (x2, después x3, y
  así, sin techo), para el resto de la partida;
- hace aparecer un `X` de reemplazo en otro lado, así que siempre quedan dos.

El multiplicador es **por jugador**, es permanente, acumula, y comer un dígito
equivocado **no lo resetea**. Multiplica **sólo los puntos de comida**: un `9`
acertado con x3 paga 2700. Los 50 del pickup, el +1 por turno y los −500 del
dígito equivocado no se multiplican nunca.

De ahí sale lo único que hay que entender para jugarlo bien: **los 50 no son el
premio**. El premio es cada dígito que todavía queda por comer, cobrado un
escalón más caro. Un pickup agarrado en la jugada 10 vale un orden de magnitud
más que el mismo pickup agarrado en la 290, y por eso `game.search` lo tasa
contra las mordidas que quedan en la partida y no contra su valor de cara —
ver la sección del multiplicador en [algoritmo.md](algoritmo.md).

Los dos multiplicadores llegan en el payload como `multiplier_1` y
`multiplier_2`, los dos arrancando en 1. Son **el único pedazo del estado que
no se puede leer del tablero**.

## Posiciones iniciales

Ambas serpientes empiezan con 3 celdas, simétricas respecto del centro:

- **A** en la fila 1, cabeza en la columna 2, mirando a la derecha.
- **B** en la anteúltima fila, cabeza tres columnas antes del borde derecho,
  mirando a la izquierda.

En 15x15 eso da exactamente el (1,2) y (13,12) que se ven en los logs. Para
otras medidas es la misma disposición rotada 180 grados, pero **es una
suposición**: todavía no hay ninguna partida no cuadrada registrada.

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

| Evento | Puntos | ¿Lo multiplica el multiplicador? |
| --- | --- | --- |
| Sobrevivir un turno | +1 | no |
| Comer el dígito servido | +`dígito` × 100 | **sí** |
| Comer cualquier otro dígito | −500 | no |
| Comer un `X` | +50 | no |
| Morir | −500 para quien muere | no |
| Que muera el rival | +1000 para quien sobrevive | no |

Morir mueve el marcador 1500 puntos. Antes de v4 eso eran quince comidas y
sobrevivir dominaba todo lo demás; ahora un solo `9` con x3 paga 2700, así que
el peso relativo cambió y **la comida puede valer más que una muerte**. El +1
por turno sigue siendo ruido: 150 puntos en toda la partida.

Gana quien tenga **más puntos** cuando la partida termina. El −500 propio y el
+1000 al sobreviviente los confirman los logs, jugada por jugada: en las diez
muertes propias de `logs/training data` el margen se movió exactamente −1500,
y en las veinte ajenas exactamente +1501 —el punto de más es el turno que nos
pagaron por mover—.

### La partida termina cuando alguien muere

Y es lo más importante de esta página después del orden de los turnos.

Morir no es sólo un golpe al marcador: **corta la partida ahí mismo**. Las 36
muertes registradas en `logs/`, `logs/training data` y `logs/aborted` son, las
36, el último evento de su archivo, con el marcador congelado donde estaba y
`remaining_moves` lejos de cero —233, 236, 220 en las más tempranas—. No hay
una sola partida en la que alguien muera y el juego siga.

De ahí sale la consecuencia que decide el campeonato: **quien va ganando por
más de 1500 ya ganó**, porque puede cobrar la diferencia caminando contra un
cuerpo. La partida termina en `ventaja − 1500`, que es positivo, y no queda
jugada del rival que pueda tocarlo. Morir no es perder automáticamente —en los
logs hay veinte partidas ganadas por el que murió— justamente por esto.

Así juega `rivaluno`, y hasta donde muestran los logs no gana de ninguna
otra manera: en las veinte partidas que nos sacó muriéndose iba ganando por
entre 1597 y 3154, y en las veinte tenía jugada legal disponible. No se
tropezó: cobró.

O sea que la partida no se decide en `remaining_moves == 0`, se decide en
cuanto alguno saca 1500 de ventaja. Es una carrera a un margen, no a un
marcador final. `game/closeout.py` tiene la regla, la evidencia y qué muertes
son lo bastante seguras como para apuntarles; `training/arena.py` siempre lo
modeló así (`play` corta con `game.dead`), aunque el bot recién lo aprendió.

## Muerte

Una jugada es fatal si la cabeza termina fuera del tablero o sobre una celda
ocupada por cualquiera de las dos serpientes. El `#` es la excepción y la
única: cobra 500 y deja a la serpiente donde está, así que **no sirve para
cerrar una partida**.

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
< {"event": "your_turn", "data": {"board": "...", "remaining_moves": 300,
   "board_size": "15x18", "side": "A", "player_1": "beto@x.com", "score_1": 0,
   "player_2": "ana@x.com", "score_2": 0,
   "multiplier_1": 1, "multiplier_2": 1,
   "turn_token": "t_01", "game_id": "g_9f"}}

> {"action": "move", "data": {"game_id": "g_9f",
   "turn_token": "t_01", "direction": "right"}}
```

`game.state.TurnState` es la vista tipada de ese `data`.
