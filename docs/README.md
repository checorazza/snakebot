# Documentación

Bot de Snake para el Code Challenge. Esta carpeta explica cómo funciona por
dentro: qué reglas tiene el juego, cómo está organizado el código, cómo decide
cada movimiento y cómo se mide si un cambio es una mejora.

## Índice

| Documento | De qué trata |
| --- | --- |
| [reglas-del-juego.md](reglas-del-juego.md) | Las reglas del Snake del challenge y el protocolo websocket |
| [arquitectura.md](arquitectura.md) | Las capas del proyecto y el recorrido completo de un turno |
| [algoritmo.md](algoritmo.md) | Cómo se elige el movimiento: análisis, tácticas y búsqueda a tres plies |
| [entrenamiento.md](entrenamiento.md) | La arena offline y cómo medir un cambio sin engañarse |
| [desarrollo.md](desarrollo.md) | Puesta en marcha, tests, lint y lo que exige CI |

## En una página

El bot se conecta por websocket al servidor del challenge. En cada turno
recibe un tablero en texto —de medida variable, sorteada por partida— y
responde con una dirección. Gana el que tenga más puntos cuando se agotan los
300 movimientos.

Desde **v11** el tablero es un cubo del que sólo se ven tres planos, y lo juega
una estrategia aparte: ver [El cubo de v11](algoritmo.md#el-cubo-de-v11). Lo que
sigue describe el juego en tablero plano.

Dos reglas mandan sobre todo lo demás. Morir cuesta 1500 puntos de diferencia,
así que buena parte de la lógica está construida alrededor de no hacerlo. Y
desde las reglas **v4** hay un multiplicador de puntaje, permanente y por
jugador, que se sube comiendo los `X` del tablero: multiplica sólo la comida,
pero como la multiplica para toda la partida, un `X` agarrado temprano vale
más que cualquier otra cosa que haya en el tablero en ese momento.

La decisión de cada turno pasa por tres etapas:

1. **`game.analysis`** lee el tablero y responde qué *tipo* de situación es
   (peligro, oportunidad de ataque, carrera por comida, tablero cerrado).
   No elige movimientos.
2. **`bot.tactics`** elige qué táctica manda este turno según ese análisis,
   siguiendo una jerarquía fija: escapar > atacar > comer > sobrevivir >
   territorio.
3. La táctica elegida decide el movimiento concreto. La que corre casi
   siempre es la de comida, que delega en **`game.search`**: juega cada
   movimiento posible, deja que el rival responda, juega nuestra mejor
   continuación y puntúa el tablero resultante.

El puntaje está documentado por el challenge desde v4. El resto de lo que se
afirma acá sobre las reglas —la geometría, el orden de los turnos, qué mata—
salió de leer los logs de partidas reales.

## Convenciones de estos documentos

- Los números medidos vienen siempre con el tamaño de muestra. Una diferencia
  sin muestra al lado es una hipótesis, no un resultado.
- Cuando un documento describe algo que se probó y **no** funcionó, lo dice.
  Ese registro evita volver a intentarlo.
