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

Tres términos, todos en puntos, para que se puedan sumar a los `dígito × 100`
que vale una comida de verdad:

| Término | Peso | Qué mide |
| --- | --- | --- |
| Comida | `FOOD_WEIGHT = 1.0` | Lo que valen los dígitos que vamos a ganar en la carrera por la ventana, cada uno descontado `0.90 ** turnos` ([`game/chain.py`](../game/chain.py), ver abajo) |
| Territorio | `TERRITORY_WEIGHT = 110.0` | Fracción del tablero que alcanzamos antes que el rival |
| Espacio | `SPACE_WEIGHT = 100.0` | Fracción de celdas que todavía alcanzamos |

Y dos correcciones que no son términos sino lecturas del tablero:

- **Los cuatro dígitos que no se pueden comer son paredes.** Nunca pisamos
  uno mientras quede otra jugada, así que un bolsillo cuya única salida es un
  dígito ajeno es un bolsillo. Si pagando los 500 se abre lugar suficiente, se
  puntúa como la multa que es; si ni así alcanza, es la muerte de siempre.
- **La salida que el rival puede pisar primero no es una salida.** La hoja se
  evalúa con el rival por mover, así que cualquier celda pegada a su cabeza es
  suya. Si a nuestra cabeza le queda una sola celda libre y es una de ésas,
  vale `DEATH_SCORE`. Si nos queda a lo sumo una que el rival no pueda tomar
  *y* al menos una que sí, es un pasillo por el que nos puede arrear, y cuesta
  `CORRIDOR_WEIGHT`. Una sola salida con el rival lejos (el hueco entre
  nuestro propio cuerpo y la pared) no cuenta: cobrarla mandó al bot a subir
  por un borde justo hacia una sombra real.
- **El lugar que contamos es el que nos queda después de su jugada.** La
  verificación de bolsillo (menos celdas que cuerpo) se hace con las celdas
  pegadas a la cabeza del rival como pared, la misma regla que
  `SafetyContext.uncontested_moves` aplica en la raíz. Un bolsillo cuya única
  boca es la celda que el rival está por pisar se lee como 138 celdas de
  tablero con el flood fill simple, y como la muerte que es con ésta.

Un bolsillo con menos celdas libres que celdas tiene nuestro cuerpo se puntúa
como la muerte que es (`DEATH_SCORE = -1500`), escalado por qué tan cerca
estuvo de alcanzar, para que un bolsillo casi suficiente igual sea mejor que
chocar contra una pared.

El territorio pesa porque la comida aparece en una celda libre al azar: a lo
largo de una partida, la porción de comida que le toca a una serpiente es
aproximadamente su porción del tablero medida así. No es un desempate
decorativo.

### La carrera por la ventana de dígitos

El tablero tiene siempre los próximos cinco dígitos, en orden, y el ciclo es
uno solo: quien come el dígito comestible corre la ventana para los dos. La
comida es entonces una carrera, y el término de comida la juega entera en
[`game/chain.py`](../game/chain.py):

1. Para cada dígito de la ventana, en orden, se calcula cuándo podría morderlo
   cada serpiente: sus pasos hasta él (BFS desde la cabeza real; Manhattan
   desde el último dígito que se comió), sin poder hacerlo antes de que el
   anterior haya sido comido, así que quien llega temprano espera al lado.
2. Se lo lleva quien pueda morderlo primero. Un empate va para quien *no*
   comió el anterior: ése está esperando al lado mientras el otro todavía
   está saliendo del dígito que acaba de comer.
3. El que pierde se supone que usó ese tiempo para ir hacia el dígito
   siguiente.
4. El valor es la suma de los que nos llevamos nosotros, cada uno descontado
   `decay ** turno`.

El primer dígito es la excepción: no se decide, se pondera. Los dos planes
—lo comemos nosotros, lo come el rival— se mezclan con la probabilidad de
llegar primero, una logística en `(su llegada − la nuestra − 0.5) / 0.7`: un
turno de ventaja lee dos a uno a favor, tres turnos es casi seguro, y el empate
apenas en contra porque la posición se juzga con el rival por mover. Eso deja
algo por ganar acercándose aunque se vaya perdiendo (los rivales dudan y se
desvían) y manda al dígito siguiente cuando se va perdiendo por mucho.

Lo que reemplaza, y por qué. El término anterior valuaba la corrida desde el
dígito comestible con descuento `0.5 ** pasos`, sin mirar al rival. Ese
descuento era lo bastante empinado como para que el bot no se comprometiera
con rutas de cinco mordiscos, pero también dejaba al término sin gradiente
más allá de seis o siete pasos: a diez pasos un 3 valía 0,20 puntos contra un
territorio que se movía cinco por un paso al costado. En las derrotas de
`logs/training data` el bot dio vueltas por las mismas cuatro o cinco celdas
durante más de cien turnos con el dígito comestible a diez o quince pasos, sin
comer nada: 150-249 en una partida completa, 448-150 en otra, con el rival
haciendo lo mismo. Contra un bot que va derecho a la comida un término que
sólo ve lo cercano cuesta poco; contra uno que corre bien cuesta la partida.

Una tentación que se midió y no funciona: acreditar la llegada temprana, para
que estar a dos pasos del *próximo* dígito valga más que estar a seis mientras
el rival todavía va camino al actual. Parece el gradiente que falta y es una
trampa: manda al bot a esperar al lado del dígito siguiente y, contra un rival
que duda frente al actual, las dos serpientes se quedan quietas. En 200
partidas contra la copia congelada del bot anterior, acreditar la mitad de la
espera bajó nuestros mordiscos de 6,2 por partida a 4,8 y subió nuestras
muertes de 19 a 32 (62% a 52% de victorias); acreditarla entera, 4,4
mordiscos y 42 muertes. El dígito que hay que correr es el de adelante.

### Los dígitos ajenos son paredes

Muerte de arena (semilla 1008, 20x19): con el 3 comestible lejos y el 4 en la
esquina superior derecha, el bot entró a la esquina a esperar al lado del 4,
el rival cerró la única celda libre por debajo, y la única jugada que quedó fue
el 4 mismo: una multa de 500 hacia un callejón de una celda. El flood fill
había contado el 4 como salida todo el camino.

### La salida que el flood fill no ve

Dos de las tres primeras muertes de arena del bot con el modelo de carrera
tenían la misma forma: corriendo por un borde con el rival una fila más
adentro, cabeza a la altura de la nuestra, cada jugada forzada durante diez
turnos hasta la pared. Flood fill y territorio leían la posición como buena
todo el tiempo, porque el lugar *estaba*: lo que no estaba era la salida. La
búsqueda no llega a verlo (la trampa se cierra dos jugadas del rival más
allá de la hoja), así que la hoja lo pregunta directamente: cuántas celdas
libres tiene nuestra cabeza, y cuántas de ésas no están pegadas a la cabeza
del rival.

### El rival que no come

El modelo de carrera supone que una serpiente a dos pasos del dígito
comestible lo va a morder al pasar. En diez partidas seguidas contra el mismo
rival no lo hizo: se acercaba a dos o tres celdas del dígito y daba vueltas
ahí durante cien turnos, comiéndolo —si lo comía— en las últimas jugadas. Y
nosotros, prediciendo que lo iba a morder en cualquier momento, nos íbamos a
esperar al lado del dígito siguiente. Dos de las diez terminaron 150-150 sin
un solo mordisco de ninguno de los dos, y el resto con uno o dos por lado; en
nueve de cada diez turnos el rival estaba más cerca del dígito comestible que
nosotros, sin comer nada.

[`game/hesitation.py`](../game/hesitation.py) guarda la única evidencia que
lo resuelve: cuántos turnos seguidos lleva el rival a dos pasos o menos del
mismo dígito comestible sin tomarlo. La carrera le suma esa cuenta a su
llegada a ese dígito —y sólo a ése: cuando se lo coman la ventana se mueve y
se lo vuelve a suponer corriendo—, así que una serpiente que lleva seis turnos
quieta se supone que se queda seis más, y la carrera por el dígito se reabre.
Un rival que corre acumula uno o dos turnos como mucho, que la carrera absorbe
sin enterarse.

Es lo único en el bot que recuerda algo entre turnos. Vive en
`TacticalStrategy`, indexado por partida, y `SnakeBot` le pide olvidar cada
partida cuando termina. La arena tiene un rival con ese hábito, `camper`
([`training/camper.py`](../training/camper.py)), para poder medirlo: ninguna
de las otras estrategias se queda quieta.

Con eso solo no alcanzaba. Reabierta la carrera, un 1 a ocho pasos con el
resto de la ventana veinte pasos más allá seguía valiendo 43 puntos más diez
por el 2 —el descuento 0,9 compuesto a lo largo de la cadena—, y ningún
término de territorio deja cruzar el tablero por eso: contra el `camper`
quedaban ocho empates 150-150 de sesenta partidas. El descuento representa lo
que el tiempo podría rendir en otra cosa, y mientras nadie come eso es nada,
así que se afloja con el estancamiento del rival: cada `TEMPO_TURNS` (10)
turnos quietos, el descuento por turno se reduce a la mitad, a un tercio, y
así hacia el valor nominal. A diecinueve turnos quietos la misma corrida vale
el triple, y el bot va a abrir la ventana. Un rival que corre acumula uno o
dos turnos y no lo nota.

Y la carrera se corta en el horizonte: un dígito que sólo podríamos morder
después de que se acaben nuestras jugadas (`remaining_moves` cuenta las de
los dos lados) no vale nada, ni lo que viene detrás.

### Lo que midió el cambio

Arena, 200 partidas por fila con la semilla 1000, lados alternados. "Anterior"
es una copia congelada del bot tal como jugaba antes del modelo de carrera
(ver [entrenamiento.md](entrenamiento.md) por la receta). Muertes son
nuestras contra las del rival.

| Enfrentamiento | Victorias | Margen | Comida | Muertes |
| --- | --- | --- | --- | --- |
| Anterior vs `greedy` | 79,0% | +1130 | 6,7 vs 6,4 | 3 / 89 |
| **Nuevo vs `greedy`** | **84,0%** | **+1605** | 11,7 vs 9,3 | 5 / 15 |
| Nuevo vs anterior | **65,5%** | **+527** | 6,5 vs 5,4 | 14 / 4 |
| Nuevo vs anterior, 400 partidas con semilla 2000 | 62,6% | +413 | 6,2 vs 5,1 | 26 / 3 |
| Nuevo sin el término de pasillo (`CORRIDOR_WEIGHT = 0`) | 64,5% | +484 | 6,5 vs 5,3 | 15 / 4 |
| Nuevo con pasillo a 80 | 65,5% | +497 | 6,5 vs 5,4 | 13 / 4 |
| Nuevo con espacio a 200 | 66,0% | +519 | 6,5 vs 5,4 | 13 / 3 |
| Nuevo con `decay` 0,95 | 63,7% | +359 | 5,1 vs 4,2 | 25 / 0 |
| Nuevo con `decay` 0,80 | 59,5% | +328 | 7,0 vs 5,9 | 18 / 1 |
| **Nuevo con territorio a 110** (el valor final) | **71,0%** | **+660** | 7,1 vs 5,9 | 9 / 1 |
| Territorio a 110, 400 partidas con semilla 2000 | 64,2% | +514 | 6,8 vs 5,6 | 22 / 4 |
| Nuevo con territorio a 165 | 68,8% | +659 | 7,5 vs 6,3 | 9 / 2 |
| Nuevo con territorio a 220 | 68,0% | +807 | 7,7 vs 6,2 | 10 / 5 |
| **Nuevo con territorio a 110 vs `greedy`** | **85,5%** | **+1738** | 11,6 vs 9,2 | 4 / 19 |
| Sólo el modelo de carrera, sin paredes ni salidas | 65,0% | +409 | 6,2 vs 5,1 | 12 / 4 |
| Anterior vs `camper`, 60 partidas | 99,2% | +4148 | 8,2 vs 0,7 | 0 / 27 |
| Nuevo con `game.hesitation` vs `camper`, 60 partidas | 93,3% | +2701 | 6,1 vs 0,3 | 0 / 5 |
| Nuevo con `game.hesitation` vs anterior | 73,8% | +755 | 8,1 vs 6,7 | 12 / 3 |
| Nuevo con `game.hesitation` vs `greedy` | 85,2% | +1673 | 11,6 vs 9,3 | 4 / 14 |
| Ídem con `decay` 0,95 vs anterior | 72,5% | +550 | 6,4 vs 5,5 | 20 / 4 |
| Ídem con `decay` 0,95 vs `camper`, 60 partidas | 82,5% | +1352 | 3,5 vs 0,3 | 0 / 4 |
| Retardo sólo en el dígito actual, más tempo y horizonte, vs `camper` | 95,0% | +1621 | 4,1 vs 0,2 | 0 / 7 |
| **Final** (retardo en toda la corrida, tempo, horizonte) vs `camper` | **98,3%** | **+3037** | 7,0 vs 0,4 | 0 / 5 |
| Final sin tempo vs `camper` | 97,5% | +3151 | 7,1 vs 0,2 | 0 / 6 |
| **Final vs `greedy`** | **89,5%** | **+1787** | 11,7 vs 9,2 | 6 / 17 |
| **Final vs anterior** | **75,5%** | **+791** | 8,3 vs 6,8 | 8 / 3 |
| Final sin tempo vs anterior | 73,5% | +744 | 8,2 vs 6,8 | 10 / 2 |

El tempo queda: contra el `camper` elimina los empates (0 contra 3) y contra
el anterior mide dos puntos mejor, ambos dentro del ruido pero del mismo lado.

Las filas sin "territorio a" corren con el peso anterior, 55.

Contra `greedy` el bot anterior ganaba sobre todo porque `greedy` se mataba
solo (89 muertes); el nuevo gana comiendo casi el doble y dejando al rival
comer menos. Contra sí mismo, el margen de +660 son unos seis mordiscos por
partida. Las tres variantes del pasillo están dentro del ruido entre sí; 40
queda por tener el mejor margen.

El territorio fue la única perilla que movió la aguja fuera del ruido: de 110
para arriba forma una meseta (68-71% de victorias, margen +660 a +807) en la
que el bot come *más* cuanto más pesa el término, porque dominar terreno es
estar bien parado para los dígitos que vienen. Se deja 110, el medio de la
meseta y el valor con menos muertes. La lectura anterior —que subir el
territorio de 55 era malo— se hizo con el término de comida de descuento 0,5,
que más allá de seis pasos valía unos pocos puntos y cualquier término lo
tapaba; el de carrera vale cientos y se defiende solo.

El costo sigue en el mismo orden: 11,3 ms por turno de promedio y 23 ms en el
peor caso sobre los 1427 turnos reales de los logs.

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
| Acreditar la llegada temprana al dígito siguiente en la carrera | **Peor**: menos comida y más muertes, ver arriba |
| Restar la corrida del rival del término de comida | El bot deja de comer: el término cambia de signo justo cuando anotamos |
| Espacio a 200 con el modelo de carrera | Dentro del ruido (51,7% contra 52,2%) |
