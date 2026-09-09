# El algoritmo

La idea de fondo: una buena jugada de Snake no es la que se acerca a la
comida, es la que maximiza los puntos esperados. Como morir mueve el marcador
1500 puntos y una comida sólo 100, sobrevivir domina casi siempre — pero
"sobrevivir" no puede volverse dar vueltas sin comer, porque las partidas se
deciden por diferencia de comida.

La decisión de cada turno tiene dos niveles: **qué situación es** y, dentro de
esa situación, **qué jugada**.

## Nivel 1: elegir la táctica

`StrategySelector` recorre una lista de prioridades y devuelve la primera que
aplica. El orden es fijo y la primera que matchea corta la búsqueda, así que
nada de abajo puede pisar a nada de arriba.

| # | Táctica | Se activa cuando |
| --- | --- | --- |
| 1 | `EscapeStrategy` | `immediate_danger` o `i_am_trappable` |
| 2 | `AttackStrategy` | `opponent_trappable`, o el score de ataque llega a `attack_threshold` (1.0) |
| 3 | `AggressiveStrategy` | El score llega a `aggressive_threshold` (1.0) |
| 4 | `FoodStrategy` | Hay comida alcanzable (`food_threshold` es 0.0) |
| 5 | `SurvivalStrategy` | `board_crowded` |
| 6 | `TerritoryStrategy` | Por defecto |

Que escapar vaya primero es deliberado: un score de ataque de 0.95 con
`immediate_danger=True` igual escapa.

En la práctica, midiendo sobre partidas simuladas, **el 98% de los turnos
caen en `FoodStrategy`**. Las demás tácticas son casos de borde, y eso está
bien: son las que evitan los desastres.

### Los umbrales de ataque, y por qué son 1.0

Antes eran 0.7 y 0.3. Cazar al rival con un score apenas prometedor resultó
ser el hábito más caro que tuvo el bot. En 250 partidas offline por
configuración, abrir la puerta desde "ya está atrapado" hacia cualquiera de
{score ≥ 0.3, espacio rival < la mitad del nuestro, < 3/4 del nuestro, < 30
celdas, < 60 celdas} costó comida en todos los casos y **duplicó nuestras
propias muertes** (de 10 a 21 cada 250), porque perseguir nos mete en los
mismos corredores que estamos tratando de cerrar.

Cerrar una trampa ya formada vale 1500 puntos. Abrir una desde cero, no —
al menos no contra rivales que se siguen moviendo. Con el umbral en 1.0 el
disparador que queda vivo es `opponent_trappable`: una trampa real y
cerrable.

`AggressiveStrategy` queda inalcanzable con la configuración por defecto
(`AttackStrategy` matchea primero con la misma condición). Se conserva porque
sigue siendo el comportamiento correcto si alguna vez cazar vale la pena, y
porque los umbrales son argumentos del constructor: se puede subir
`attack_threshold` y la táctica revive.

### El umbral de comida, y por qué es 0.0

Éste fue el agujero de puntos más grande que se encontró en los logs.

La condición pedía además `food_race_winnable`, y ese campo miraba **sólo la
comida más cercana**. Si el rival estaba más cerca de una de las tres, el bot
abandonaba la comida por completo y caía a `TerritoryStrategy` a dar vueltas.
Eso pasaba en el **34% de todos los turnos** de las derrotas por puntos
analizadas — unos 51 turnos por partida sin hacer nada productivo mientras el
rival comía.

Hoy `food_race_winnable` responde si *alguna* comida alcanzable es ganable, y
el objetivo se elige entre ésas. Que la más cercana esté disputada significa
ir a otra, no dejar de comer.

## Nivel 2: elegir la jugada

Cada táctica resuelve el movimiento a su manera.

- **`EscapeStrategy`** ignora comida y rival: entre las jugadas que garantizan
  sobrevivir más turnos (simulando hasta 5 con los cuerpos congelados, ver
  `game.simulate`), elige la que deja más lugar.
- **`AttackStrategy`** minimiza el espacio alcanzable del rival, desempatando
  por el espacio que nos deja a nosotros. Cerrar la salida ajena desde adentro
  de un corredor propio es cómo un ataque se convierte en un intercambio.
- **`FoodStrategy`** delega en la búsqueda a tres plies, que es lo que sigue.
- **`SurvivalStrategy`** y **`TerritoryStrategy`** maximizan espacio
  alcanzable, la primera filtrando además las jugadas que nos aíslan.

## La búsqueda a tres plies

Vive en [`game/search.py`](../game/search.py) y es lo que corre en el 98% de
los turnos.

Todo lo demás en el proyecto juzga una jugada contra el tablero **tal como
está ahora**. Eso no puede ver una jugada cuyo costo aparece *después* de que
el rival responde: la comida que tomamos y que le entrega la mitad buena del
tablero, o el corredor que está bien hasta que el rival se para en su boca.

Entonces: se juega cada movimiento seguro, se deja que el rival responda, se
juega nuestra mejor continuación, y se puntúa el tablero que queda.

**El tercer ply** es el que ve una trampa que se cierra más allá de la
respuesta inmediata del rival. La única muerte real de los logs de septiembre
(16x12, turno 81) tiene exactamente esa forma: entre los turnos 76 y 80 el
espacio sobrevivible se mantuvo cómodo en 153-160 celdas, y una sola jugada
del rival lo llevó a 7 al sellar la única salida. Con dos plies era invisible.

Mirar un movimiento más **baja nuestras muertes casi a la mitad**: 22 contra
42 en 700 partidas mano a mano, y 16 contra 72 frente a `GreedyStrategy`.
Cuesta unas 2,6 veces más tiempo, que sigue siendo nada.

### La evaluación

Tres términos, todos en puntos, para que se puedan sumar a los +100 que vale
una comida de verdad:

| Término | Peso | Qué mide |
| --- | --- | --- |
| Distancia al objetivo de comida | `STEP_COST = 6.0` por paso | Qué tan lejos quedamos de la comida que vale la pena |
| Territorio | `TERRITORY_WEIGHT = 55.0` | Fracción del tablero que alcanzamos antes que el rival |
| Espacio | `SPACE_WEIGHT = 100.0` | Fracción de celdas que todavía alcanzamos |

Un bolsillo con menos celdas libres que celdas tiene nuestro cuerpo se puntúa
como la muerte que es (`DEATH_SCORE = -1500`), escalado por qué tan cerca
estuvo de alcanzar, para que un bolsillo casi suficiente igual sea mejor que
chocar contra una pared.

El territorio pesa porque la comida aparece en una celda libre al azar: a lo
largo de una partida, la porción de comida que le toca a una serpiente es
aproximadamente su porción del tablero medida así. No es un desempate
decorativo.

### La respuesta del rival

Se mezcla en vez de minimizarse. `PESSIMISM = 0.15` asume mayormente una
respuesta cualquiera y sólo en parte la peor.

Subir el pesimismo cuesta de forma consistente. En 400 partidas contra este
mismo bot: 0.5 mide 44,4% y 1.0 mide 43,0%, contra el 47,9% que mide el bot
enfrentado a una copia idéntica de sí mismo — ese espejo debería dar 50%, y la
diferencia es el piso de ruido.

Asumir siempre lo peor juega demasiado tímido porque en un tablero abierto casi
siempre existe *alguna* respuesta que se ve mal para nosotros, y rechazar toda
jugada que tenga una es rechazar jugar.

Si **todas** las respuestas del rival lo matan, la posición vale
`KILL_SCORE = +1500`.

### Costo

Unos 10 ms por turno de promedio y 20 ms en el peor caso sobre los tableros
reales de los logs. El costo sigue al área: en un 20x20 sube a 18 ms de
promedio con picos de 24 ms. El servidor da tiempo de sobra en cualquiera de
las medidas.

### Sobre el tamaño variable del tablero

Los pesos de territorio y espacio están normalizados por el área, así que no
dependen de la medida. `STEP_COST` no: es un costo absoluto por paso, y en un
tablero grande las distancias son mayores, con lo cual la comida pesa más
frente al territorio que en uno chico.

Se probó escalarlo por el semiperímetro para que un paso cueste siempre la
misma fracción del tablero. En 400 partidas midió 49,4% contra la versión sin
escalar: dentro del piso de ruido. No se aplicó — el ajuste hecho en 15x15
transfiere a todo el rango sin retocarlo.

## El orden del cuerpo: un error que costó partidas

Para saber qué celda libera la cola hay que conocer el orden cabeza-cola, y el
tablero no lo dice: sólo dice qué celdas están ocupadas.

La reconstrucción obvia es caminar desde la cabeza por celdas adyacentes. Es
exacta mientras el cuerpo sea un camino simple, y es tentador suponer que
siempre lo es. **No lo es**: el camino de una serpiente nunca se superpone
consigo mismo, pero muy seguido corre pegado a sí mismo, y dos celdas que se
tocan en el tablero no tienen por qué ser consecutivas a lo largo del cuerpo.
La caminata corta camino.

Comparando la cola reconstruida contra la celda que la serpiente realmente
liberó en su siguiente jugada, sobre 30.292 posiciones de los logs:

| Largo del cuerpo | Cola equivocada |
| --- | --- |
| 5-9 | 12,3% |
| 10-14 | 19,7% |
| 15-19 | 27,2% |
| 20-24 | 33,6% |
| 25+ | **39,3%** |

19,3% en total, y peor justo cuando el bot se muere. En una derrota registrada
la caminata liberó una celda pegada a un bolsillo de una sola celda, así que la
búsqueda puntuó meterse ahí como si abriera a 196 celdas, lo prefirió sobre una
jugada con 194 celdas realmente libres, y murió dos turnos después.

[`game/bodies.py`](../game/bodies.py) camina igual pero **informa si tuvo que
elegir**. Un paso con exactamente un vecino sin visitar está forzado por el
tablero y es correcto; el primer paso con dos o más es una adivinanza, y de ahí
en adelante el orden no es confiable. Cuando no lo es, el cuerpo se mantiene
entero en vez de liberar una cola que no sabemos cuál es: eso subestima el
espacio disponible y nunca lo inventa.

Medido en 600 partidas por enfrentamiento, arreglarlo dejó la fuerza de juego
igual dentro del ruido y **bajó nuestras muertes entre un tercio y un 40%**
(24 vs 41, 22 vs 33, 17 vs 28 según el rival).

## Cosas que se probaron y no funcionaron

Vale la pena dejarlas anotadas para no repetirlas. Todas se midieron en la
arena contra las demás estrategias del repositorio.

| Idea | Resultado |
| --- | --- |
| Elegir la comida que ganamos por mayor margen | **23%** de victorias: mucho peor. Perseguir el margen es perseguir comida lejana |
| Exigir ganar la carrera por 1 o 2 pasos de más | Peor: sube nuestras muertes |
| Contar los empates como carreras ganadas (movemos primero) | Peor: nos mete en celdas disputadas |
| Término extra por quedar cerca de la *próxima* comida | Dentro del ruido |
| Preferir jugadas pegadas a obstáculos (compactar el espacio libre) | Peor |
| Predecir la jugada del rival en vez de temerle a sus cuatro celdas | Peor: menos miedo, más muertes |
| Relajar el requisito de espacio sobre el final de la partida | Sin efecto |
| Filtro de supervivencia más profundo antes de comprometerse | Habría salvado 1 de 16 muertes reales: no paga su costo |
| Reajustar el peso de territorio (0,15 a 0,85) | Todo dentro del ruido |
