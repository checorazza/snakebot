# El algoritmo

La idea de fondo: una buena jugada de Snake no es la que se acerca a la
comida, es la que maximiza los puntos esperados. Morir mueve el marcador 1500
puntos, así que sobrevivir domina casi siempre — pero "sobrevivir" no puede
volverse dar vueltas sin comer, porque las partidas se deciden por diferencia
de comida.

Desde las reglas **v4** ese "casi siempre" es bastante menos holgado: una
comida ya no vale 100 sino `dígito × 100 × multiplicador`, y un `9` con x3
paga 2700, más que la muerte entera. El equilibrio entre miedo y hambre se
corrió hacia el hambre, y encima aparecieron los pickups `X`, que no dan
puntos casi (50) pero cambian el precio de todo lo que viene después. Ver
[reglas-del-juego.md](reglas-del-juego.md) para las reglas y
[El multiplicador](#el-multiplicador) más abajo para cómo se tasa.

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

Que escapar vaya antes que atacar es deliberado: un score de ataque de 0.95
con `immediate_danger=True` igual escapa. Hubo un nivel 0 por encima de
escapar y v7 se lo llevó: ver [Lo que v7 se llevó](#lo-que-v7-se-llevó).

En la práctica, midiendo sobre partidas simuladas, **el 98% de los turnos
caen en `FoodStrategy`**. Las demás tácticas son casos de borde, y eso está
bien: son las que evitan los desastres.

### Lo que v7 se llevó

Acá había una táctica, `CloseOutStrategy`, que ocupaba el lugar 0 de la lista
y ganaba partidas **chocando a propósito**. Tenía sentido con las reglas de
entonces: una muerte cortaba la partida y movía el marcador 1500, así que una
ventaja mayor que eso ya era una victoria terminada y lo único que faltaba era
cobrarla. Medía 62,7% contra una copia de sí misma sin la regla, sobre 300
partidas, y convertía 52 de 108 derrotas registradas.

**v7 (7/10/2026) le sacó las tres patas de una vez**: chocar no corta la
partida, no le paga nada al rival, y encima nos vacía el puntaje la primera
vez ([reglas-del-juego.md](reglas-del-juego.md#v7-chocar-ya-no-termina-la-partida)).
De ser la mejor jugada del tablero pasó a ser la peor. La táctica está
borrada, no apagada, y con ella se fue la casilla que la elegía en la pantalla
inicial.

Se fue también el horizonte acotado del término de multiplicador, que vivía de
la misma premisa: si la partida terminaba en un margen de 1500, un escalón
sólo multiplicaba las mordidas de acá a ahí. No termina ahí, así que el
horizonte volvió a ser `moves_left` —ahora 200 jugadas por lado, no 150.

Lo que queda en su lugar es un modelo de riesgo y no una táctica:
[`game/crash.py`](../game/crash.py) dice qué cuesta un choque, y cuesta cosas
distintas en cada posición. Ver
[Lo que cuesta chocar](#lo-que-cuesta-chocar) más abajo.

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

Territorio y espacio van **multiplicados junto con la comida**, que es de lo
que son proxy: el territorio vale puntos sólo en la medida en que la porción
del tablero de una serpiente es su porción de los dígitos que vienen, y esos
dígitos valen nuestro multiplicador por su valor de cara.

Sin escalar se apagaron solos cuando llegó v4. Medido sobre los tableros
registrados: territorio aportaba 47 puntos y espacio 94, contra un término de
comida de 2493 — una relación de 26 a 1, cuando los pesos se habían ajustado a
una de 2,7 a 1. Escalarlos devuelve exactamente esa relación.

**Lo que no hace es ganar más partidas, hasta donde se pudo medir.** 2.400
partidas por brazo contra `hungry`: 49,0% contra 48,4%, diferencia +0,6% con
intervalo [-2,2%, +3,4%], y margen apareado +468 por partida (t = 1,18, mejor
en 15 de 24 semillas). El punto estimado es positivo en las dos métricas y
ninguna empeora, pero el efecto —si existe— es más chico que los 2,8 puntos
que esta muestra puede ver. Se deja puesto porque corrige una relación que v4
rompió en silencio, no porque esté demostrado que gane.

| Término | Peso | Qué mide |
| --- | --- | --- |
| Comida | `FOOD_WEIGHT = 1.0` | Lo que valen los dígitos que vamos a ganar en la carrera por la ventana, cada uno descontado `0.90 ** turnos` ([`game/chain.py`](../game/chain.py), ver abajo), **por nuestro multiplicador** |
| Multiplicador | `PICKUP_WEIGHT = 1.0` | Los escalones que ya tenemos de ventaja, más el mejor `X` que lleguemos a agarrar (ver abajo) |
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
como la muerte que es, escalado por qué tan cerca estuvo de alcanzar, para que
un bolsillo casi suficiente igual sea mejor que chocar contra una pared.

### Lo que cuesta chocar

Ya no es un número. Hasta v6 era `DEATH_SCORE = -1500` —500 de multa y 1000 al
que sobrevivía— más todas las mordidas que la partida tenía por delante, que
es la parte que el número plano no veía y que importaba bastante más que él.

Desde v7 un choque no termina nada, así que no hay partida que perder: hay una
jugada perdida y tres celdas de largo. Lo que sí cuesta son dos cosas, y
ninguna es constante ([`game/crash.py`](../game/crash.py)):

- **El puntaje.** El primer choque de la partida se lo lleva entero; los
  siguientes, 500. O sea que el mismo choque es casi gratis para un bot que no
  tiene nada guardado y ruinoso para uno que va ganando — que es exactamente
  la forma correcta, y la contraria a la de una multa plana.
- **La cola.** Todo lo que pasa de la tercera celda se convierte en comida que
  el rival puede comer, a 100 la celda por **el multiplicador de ellos**. Una
  serpiente larga que choca le regala un reguero que vale más que varios
  dígitos.

`_crash_score` es esa cuenta y `_their_crash_value` es la misma vista del otro
lado: lo que vale que choquen ellos, que ya no es un +1000 sino lo que pierden
más la cola que nos dejan.

Dos consecuencias que invierten razonamientos viejos de este archivo. Un
bolsillo más chico que el cuerpo **ya no es una muerte diferida**: es un choque
diferido, y el choque es además la salida, porque volver a tres celdas libera a
una serpiente que no entra en ningún lado. Y quedarse sin jugadas legales
tampoco termina nada: `_our_best` lo puntúa como el choque que fuerza.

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

### El multiplicador

Un `X` paga 50 y sube un escalón el multiplicador, que multiplica comida y
nada más. Los 50 son la parte que no importa: lo que vale un escalón es **cada
dígito que todavía queda por comer, cobrado una vez más**. Así se tasaba:

```
escalón = moves_left / TURNS_PER_BITE * AVERAGE_BITE_POINTS
```

Hoy el horizonte no es `moves_left` sino hasta dónde llega la partida antes de
que alguien la cierre — ver [Cuántas mordidas quedan de
verdad](#cuántas-mordidas-quedan-de-verdad) más abajo, que es el cambio más
grande que tuvo este término. El resto de esta sección sigue valiendo tal cual;
lo único que cambió es qué número se pone en el numerador.

`TURNS_PER_BITE = 15.0` y `AVERAGE_BITE_POINTS = 430.0` salen del arena: a qué
ritmo come el bot y cuánto paga la mordida promedio. Con 200 jugadas por
delante eso da ~5700 puntos, más que cualquier otro término del tablero — y
está bien que así sea, porque es verdad. Un pickup agarrado en la jugada 10
casi duplica el resto de la partida; el mismo pickup en la 290 vale sus 50.
La fórmula lo dice sola, porque `moves_left` la escala.

El término tiene dos mitades y **las dos son necesarias**:

- `_pickup_value` tasa el mejor `X` que alcancemos primero, descontado
  `0.90 ** pasos`. **Se cede exactamente uno**: aquel al que el rival llega
  antes y más rápido. El otro se sigue tasando, porque la jugada con la que
  el rival se lleva el suyo es la jugada con la que deja el nuestro.

  Al principio se cedían *todos* los que el rival tuviera más cerca, y eso
  costó tres partidas registradas: cuando estaba más cerca de los dos —el
  **31% de los turnos** de los logs— el término daba cero redondo y nada en
  el tablero tiraba del bot hacia ningún pickup. Esos turnos se iban en
  territorio, el bot quedaba más lejos del siguiente, y volvía a llegar
  segundo. Una serpiente sólo puede estar en un lugar: se cede uno.
- `_held_multiplier` tasa los escalones que **ya tenemos**, menos los de él,
  cada uno al mismo precio. Es el mismo número en todas las jugadas que no
  agarran un pickup, así que no cambia ninguna decisión ordinaria.

Esa segunda mitad es la que hace que la primera no sea una trampa, y es la
tercera vez que este proyecto tropieza con la misma piedra: **un término que
premia *acercarse* a un premio, sin nada que acredite el premio una vez
tomado, hace que el bot se quede al lado cobrando la promesa para siempre.**
Con sólo la mitad de acercamiento, quedarse al lado de un `X` valía 1838 y
comerlo valía 50, y el bot dio vueltas alrededor de uno durante una partida
entera sin tocarlo. Con las dos mitades, comerlo sube `_held_multiplier` en
exactamente lo que la otra prometía, y como la promesa está descontada por
distancia y la tenencia no, agarrarlo siempre gana.

Se le restan los escalones del rival porque el multiplicador, a diferencia del
ciclo de dígitos, **no es compartido**: un pickup que agarra él vale lo mismo
para él que lo que valía para nosotros. (Ojo que esto *no* es lo mismo que
netear su corrida de comida, que se probó y fue un desastre — ver abajo.)

#### Lo que midió

Control: **el mismo bot con `pickup_weight=0.0`** — código idéntico, misma
profundidad, ciego nada más que a esta regla (ver
[entrenamiento.md](entrenamiento.md)). Lados alternados.

| Semilla | Partidas | Victorias | Margen | Comida | Muertes |
| --- | --- | --- | --- | --- | --- |
| 1000 | 40 | 90,0% | +15662 | 8,0 vs 10,6 | 1 / 0 |
| 2000 | 60 | 91,7% | +16840 | 7,9 vs 10,1 | 1 / 3 |

91,0% sobre las 100 partidas juntas. Lo que hay que mirar no es el porcentaje
sino la columna de comida: **el bot come menos dígitos que el control y gana
igual por 16 mil puntos.** Está cambiando mordidas por multiplicador a
propósito, y el cambio paga de sobra. Es exactamente lo que la regla premia y
es la razón por la que un bot que la ignore no tiene con qué competir, por
bien que corra la carrera de dígitos.

Contra `greedy`, 60 partidas: **100%**, 60W-0L, margen +29869 (antes de v4
medía 89,5% y +1787).

#### El peso, barrido (y barrido mal la primera vez)

El primer barrido se hizo contra el control ciego y midió 0,5 → 85,0%,
1,0 → 90,0% y 2,0 → 85,0%, con 1,0 y 2,0 empatados en margen. **Estaba mal
medido**: contra un rival que no va por los `X` el peso no decide nada, porque
los agarramos igual (ver [entrenamiento.md](entrenamiento.md)). Que el valor
haya terminado siendo el mismo es suerte, no confirmación.

Repetido contra `hungry` —este mismo bot, cambiando sólo este número—, una
primera corrida de 100 partidas dio 1,0 → 51,0% y 2,0 → **60,0%**, y por un
rato pareció que el óptimo estaba al doble. **No se reprodujo.** Con dos
semillas más, el A/B limpio queda así (el valor nuevo escrito como 2,75, que
es 2,0 re-expresado para las tasas corregidas de abajo):

| Rival | Peso 1,374 (el de siempre) | Peso 2,75 |
| --- | --- | --- |
| `hungry`, semilla 900 | 51,0% / -927 | 52,0% / +1048 |
| `hungry`, semilla 1500 | 55,0% / +2433 | 56,0% / +259 |
| `hungry`, semilla 2500 | 55,0% / +1870 | 55,0% / -77 |
| **promedio** | **53,7% / +1125** | **54,3% / +410** |
| `farmer`, 60 partidas | **93,3% / +17091** | 83,3% / +14679 |
| `blind`, 100 partidas | 87,0% | 87,0% |

Empate en victorias contra `hungry`, peor margen, y diez puntos menos contra
`farmer`. **El peso se queda donde estaba.** El 60,0% era una corrida sola y
no debería haberse escrito como resultado antes de repetirla; queda acá como
recordatorio de que una corrida de 100 partidas tiene un error estándar de 5
puntos y que la diferencia de 51% a 60% cabe adentro de dos.

Lo que el peso alto sí hace es **cambiar muertes por mordidas**: 21/18 muertes
en vez de 23/7, y 5,1 mordidas por partida en vez de 6,6. Las dos se cancelan.

Y deja a la vista lo que sí es una pista abierta: **contra un rival que
disputa los `X`, este bot se muere tres veces más que él** (22-24 por cada 100
partidas contra 5-9), mientras que contra `blind` se muere una o dos veces en
100. Eso no está explicado y es la punta por la que hay que seguir; pagarlo
con mordidas no es la forma de cobrarlo.

#### Las tasas de mordida estaban viejas

`TURNS_PER_BITE` y `AVERAGE_BITE_POINTS` son con lo que se tasa un escalón de
multiplicador, y estaban en 15,0 y 430,0 — ajustados sobre partidas **pre-v4**.
Medido sobre las 14 partidas v4 registradas: 99 mordidas en 2163 jugadas
propias es una cada **21,8**, y los dígitos que se comen promedian **4,55** y
no el 4,3 de un 1..9 uniforme.

La diferencia no es un error de medición, es la regla nueva: desde que un
tercio de las jugadas se va en pickups, entre mordida y mordida pasa la mitad
más de tiempo. Con 15,0 el término prometía un 45% más de mordidas futuras de
las que hay.

#### El horizonte, y el rodeo que dio

El término se tasa contra `moves_left`, y conviene dejar anotado el rodeo
porque la lección no es sobre este número sino sobre medir contra una regla
que se va a mover.

Entre el 26/09 y el 07/10 el horizonte **no** fue `moves_left`. Bajo v6 la
partida terminaba en cuanto alguien sacaba 1500 de ventaja y se mataba para
cobrarla, así que un escalón de multiplicador sólo multiplicaba las mordidas
de acá hasta ahí —unas 60 jugadas, no 150—. Los logs del 26/09 lo pedían a
gritos: 6 mordidas nuestras contra 32, tomando *más* pickups que el rival, y
una partida que llegó a **x15 con cero puntos de comida**. El horizonte
acotado lo corrigió y midió 62,7% sobre 300 partidas contra el control.

v7 borró la premisa: ya no se termina en un margen, se terminan las 400
jugadas. El horizonte volvió a `moves_left`, que ahora son 200 por lado.

Lo que sobrevive del episodio es la forma del error, que este archivo ya
cometió tres veces de otras maneras: **un término que tasa contra un futuro
que no va a pasar**. Y una nota de método — el cambio estaba bien medido y
duró once días, porque lo que cambió no fue la medición sino el juego.

### Las bombas se rodean, no se negocian

Una explosión vacía el puntaje, igual que el primer choque, y a diferencia del
choque puede pasar **muchas veces**: cada bomba se gasta, pero aparece otra. Lo
que podría ser el riesgo más caro del tablero resulta ser el más barato de
manejar, y por una sola razón: **nunca hay nada comestible dentro de una zona**
([reglas-del-juego.md](reglas-del-juego.md#v8-bombas-de-proximidad)). No hay
nada que ganar entrando, así que no hay nada que pesar — se rodean y listo.

El bot las trata en tres lugares y en ninguno como un término del puntaje:

- **`SafetyContext.blast`** marca cada celda donde terminar una jugada hace
  explotar algo, y `safe_moves` las tacha como tacha un dígito equivocado:
  fuera de las jugadas que valen la pena, pero sólo mientras quede algo que
  jugar. Entre una zona y un choque, la zona gana — cuesta el puntaje y nada
  más.
- **`_worth_searching`** hace lo mismo con las jugadas que la búsqueda
  siquiera considera, y eso **hubo que arreglarlo** (ver abajo).
- **`_reach` y `_their_reach`** las amurallan para contar distancias, **las
  dos**. Es la parte fácil de olvidar: la zona se puede caminar, así que un
  BFS que la cruza informa que un dígito está a tres pasos cuando el camino
  real da la vuelta y son siete. Y cobrarle el rodeo a un solo lado es peor
  que no cobrárselo a ninguno, porque todo lo que usa las dos distancias —el
  reparto de territorio y la carrera de [`game/chain.py`](../game/chain.py)—
  las compara.

#### Dejárselo al precio no alcanzaba

En las seis partidas v8 del 14 al 16/10 **pisamos siete zonas y ellos una**. Y
las siete salieron de la búsqueda, no de las tácticas: `best_move` recorría
`non_crashing_moves`, que incluye las zonas, y la única defensa era el precio
que cobra `_with_any_blast`.

El precio pierde la discusión, y por una razón que se retroalimenta. Una
explosión cuesta **el puntaje**, y en las siete nuestro puntaje era 16, 7, 2,
191, 3082, 4 y 236 — ya vaciado por la bomba anterior. Con el marcador en
cero la explosión cuesta el piso de 500 y nada más, así que cualquier migaja
posicional la supera: los márgenes con los que ganó la jugada sucia fueron
**0, 0, 4, 7, 26, 242 y 3464 puntos**. Cada bomba compraba barata la
siguiente.

Nunca tendría que haber sido un intercambio. Adentro de una zona no hay nada
comestible, así que entrar no compra nada que no se consiga esperando un
turno. `_worth_searching` lo vuelve una regla —nunca mientras haya otra cosa
que jugar— y sobre esas mismas siete posiciones registradas el bot ahora entra
en **cero**.

Lo que el arreglo **no** explica, y queda anotado para no inventarlo: seguimos
estando más cerca del dígito comestible sólo el 44% de los turnos y de un
pickup el 42%. La simetría de `_their_reach` parecía la candidata y se midió:
51% contra 52% de turnos leídos como parejos o mejores. No es eso.

`_with_any_blast` cobra la explosión cuando igual pasa, y `_their_blast` hace
la cuenta espejo: lo que ellos pierden al meterse en una zona mueve el margen
igual que lo que ganamos nosotros. Las dos gastan la bomba, así que ninguna
hoja más profunda la cobra dos veces.

Y las dos se apagan solas pasada la ronda 150: `still_armed` mira el reloj y
`blast` queda vacío, con lo cual el último cuarto de la partida se juega sobre
un tablero sin zonas prohibidas.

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

La tanda siguiente de logs (34 partidas, 10-20-4) mostró la imagen espejo:
el rival a diez celdas del dígito, no más cerca que nosotros, y nosotros
esperando junto al dígito siguiente a que él abriera la ventana. Cuatro
empates 150-150 más. Y también lo contrario: un rival que se queda ocho turnos
a un paso de un dígito dando la vuelta a su propio cuerpo, y después lo come.
Leer eso como campamento reabrió la carrera y nos hizo abandonar un 6 seguro a
tres pasos para correr por un 5 a ocho, que el rival se comió.

[`game/hesitation.py`](../game/hesitation.py) guarda las dos evidencias que
lo resuelven, ambas leídas de cómo cambia el tablero de un turno al otro, y
las funde en una sola cuenta, `their_delay`:

- cuántos turnos seguidos lleva el rival a `REACH` (2) pasos o menos del
  mismo dígito comestible sin tomarlo —un rival que corre está ahí uno o dos
  turnos como mucho—;
- cuántos turnos lleva la ventana sin moverse más allá de `STANDOFF_TURNS`
  (30): nadie come, estén donde estén las dos serpientes. Es lo que resuelve
  el espejo del rival que flota lejos, y cuenta **sólo mientras vamos
  perdiendo por puntos**. Un empate que vamos ganando o empatando es un
  resultado que conviene conservar, y romperlo contra una serpiente que
  flota cerca del dígito casi siempre le regala el dígito: rompiendo todos
  los empates, contra la copia congelada trece empates se volvieron doce
  derrotas (69,0% contra 75,5%). Uno que vamos perdiendo ya es una derrota, y
  salir a buscar el dígito sólo puede mejorarla.

La carrera le suma la mayor de las dos a la llegada del rival a cada dígito
de la ventana —a todos, no sólo al actual: sumarla sólo al actual hacía que
quedarse al lado del dígito valiera más que comerlo, porque la corrida se
valuaba con el rival quieto mientras el dígito estaba en el tablero y
corriendo a toda velocidad en cuanto lo tomábamos—. Una serpiente que lleva
diez turnos quieta se supone que se queda diez más, y la carrera se reabre.

La misma cuenta afloja el descuento. El descuento representa lo que el tiempo
podría rendir en otra cosa, y mientras nadie come eso es nada: cada
`TEMPO_TURNS` (10) turnos quietos el descuento por turno se reduce a la
mitad, a un tercio, y así hacia el valor nominal. Sin esto, reabierta la
carrera, un 1 a ocho pasos con el resto de la ventana veinte pasos más allá
seguía valiendo 43 puntos más diez por el 2 —el 0,9 compuesto a lo largo de
la cadena—, y ningún territorio deja cruzar el tablero por eso.

Dos lecturas que midieron peor, anotadas para no repetirlas. Contar los
turnos en que el rival **no se acerca** al dígito, esté donde esté, atrapa el
espejo lejano pero también dispara con cualquier corredor que da vueltas
buscando posición: contra la copia congelada del bot anterior costó siete
puntos de victorias y subió nuestras muertes de 8 a 20 en 200 partidas,
porque seguíamos disputando dígitos al lado de una serpiente que domina el
terreno alrededor. Y perdonar los primeros turnos quietos (una gracia para la
que da la vuelta a su propio cuerpo junto al dígito, que fue lo que pasó en
un log) costó un mordisco por partida contra el `dawdler`: la espera es
justamente cuando el dígito está para tomarlo.

Es lo único en el bot que recuerda algo entre turnos. Vive en
`TacticalStrategy`, indexado por partida, y `SnakeBot` le pide olvidar cada
partida cuando termina. La arena tiene dos rivales con esos hábitos
([`training/camper.py`](../training/camper.py)): `camper`, que se planta a
dos celdas del dígito y no lo come, y `dawdler`, que se acerca, espera ocho
turnos al lado y recién entonces lo come. Ninguna de las otras estrategias se
queda quieta.

Y la carrera se corta en el horizonte: un dígito que sólo podríamos morder
después de que se acaben nuestras jugadas (`remaining_moves` cuenta las de
los dos lados) no vale nada, ni lo que viene detrás.

### Lo que midió el cambio

Arena, lados alternados, semilla 1000 salvo donde se aclare. **Anterior** es
una copia congelada del bot tal como jugaba antes del modelo de carrera (ver
[entrenamiento.md](entrenamiento.md) por la receta). `camper`, `dawdler` y
`hoverer` son los tres hábitos de estancamiento leídos de los logs
([`training/camper.py`](../training/camper.py)). Muertes son nuestras contra
las del rival.

#### Dónde está el bot hoy

Las filas marcadas **pre-v4** se midieron antes del multiplicador y no son
comparables con las de después: con la comida multiplicada, los márgenes de
v4 están en otra escala. Se dejan porque siguen diciendo algo sobre muertes y
sobre comida, que la regla nueva no tocó.

| Rival | Victorias | Margen | Comida | Muertes |
| --- | --- | --- | --- | --- |
| `greedy`, 60 partidas, reglas v4 | 100% | +29869 | 9,0 vs 10,0 | 0 / 3 |
| `greedy`, 200 partidas, pre-v4 | 89,5% | +1787 | 11,7 vs 9,2 | 6 / 17 |
| Anterior, 200 partidas | 74,0% | +778 | 8,5 vs 7,0 | 11 / 3 |
| Anterior, 400 partidas, semilla 2000 | 69,5% | +635 | 8,4 vs 7,2 | 25 / 6 |
| `camper`, 60 partidas | 98,3% | +3037 | 7,0 vs 0,4 | 0 / 5 |
| `dawdler`, 60 partidas | 100% | +2593 | 7,4 vs 2,3 | 0 / 8 |
| `hoverer`, 60 partidas | 95,8% | +2043 | 5,2 vs 0,1 | 0 / 2 |

El bot anterior contra esos mismos rivales de estancamiento gana casi todas
—`camper` 99,2%, `dawdler` 95,8%, `hoverer` 94,2%— pero por muertes ajenas
(27, 17 y 14 en 60 partidas) y no por comer: el rival que da vueltas sin
comer termina metiéndose solo en un rincón. El nuevo gana sin que nadie se
muera, que es lo que transfiere a un rival de verdad.

Contra `greedy` pasa lo mismo al revés: el anterior medía 79,0% sobre todo
porque `greedy` se mataba solo (89 muertes en 200 partidas); el nuevo mide
89,5% comiendo casi el doble (11,7 contra 6,7) y dejando al rival comer
menos.

#### Cada pieza, con y sin

Todo contra el anterior, 200 partidas, salvo las filas que nombran otro rival.

| Pieza | Sin ella | Con ella |
| --- | --- | --- |
| Modelo de carrera (contra el descuento plano `0.5 ** pasos`) | 79,0% vs `greedy` | 84,0% vs `greedy` |
| Dígitos ajenos como paredes, y la salida que el rival pisa primero | 65,0% | 65,5% |
| Territorio a 110 en vez de 55 | 65,5% | 71,0% |
| `game.hesitation`, cuenta a dos pasos | 71,0% | 73,8% |
| Tempo (aflojar el descuento) | 73,5% | 75,5% |
| Tempo, contra `camper` | 97,5% | 98,3% |
| Empate largo como estancamiento, contra `hoverer` | 89,2% (13 empates) | 95,8% (3) |
| Ídem contra el anterior | 75,5% | 74,0% |

Los barridos que no movieron nada fuera del ruido: pasillo a 0, 40 y 80
(64,5%, 65,5%, 65,5%), espacio a 200 (66,0%), pesimismo a 0,5 (51,5% cuando
la base medía 52,2%). Los que midieron claramente peor: `decay` 0,80 (59,5%)
y 0,95 (63,7%) contra 0,90; territorio a 165 y 220 (68,8% y 68,0%).

El territorio fue la perilla que más movió la aguja: de 110 para arriba forma
una meseta (68-71% de victorias, margen +660 a +807) en la que el bot come
*más* cuanto más pesa el término, porque dominar terreno es estar bien parado
para los dígitos que vienen. Se deja 110, el medio de la meseta y el valor
con menos muertes. La lectura anterior —que subir el territorio de 55 era
malo— se hizo con el término de comida de descuento 0,5, que más allá de seis
pasos valía unos pocos puntos y cualquier término lo tapaba; el de carrera
vale cientos y se defiende solo.

El empate largo es la pieza más acotada de todas: contra el `camper` y el
`dawdler` no cambia un solo resultado (98,3% y 100% con y sin él), porque a
esos dos los agarra la cuenta de dos pasos; contra el `hoverer` convierte
trece empates en victorias; y contra el anterior cuesta punto y medio, dentro
del ruido. Es decir, hace una cosa y sólo una: desempatar el espejo.

Cobrarlo también cuando vamos ganando o empatando es mucho peor (69,0% contra
el anterior): romper un empate que no estamos perdiendo, contra una serpiente
parada cerca del dígito, casi siempre le regala el dígito.

El costo sigue en el mismo orden: 14,7 ms por turno de promedio y 36 ms en el
peor caso sobre los 4330 turnos reales de los logs, contra un presupuesto de
segundos. Sobre esos mismos turnos el bot se acerca al dígito comestible el
77,2% de las veces, contra el 73,9% de las jugadas que realmente se jugaron.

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

### La búsqueda dejó de buscar, y no importó

Una medición que vale la pena dejar escrita porque la hipótesis era buena y
la respuesta fue que no.

`TIME_BUDGET` no limita la búsqueda base de tres plies: limita cuántas rondas
*extra* se agregan encima. Se fijó en 0,12 s cuando un turno costaba unos 12
ms, explícitamente como un orden de magnitud más de lo que el bot necesitaba.
En un tablero v8 de 20-30 por lado un turno cuesta **31 ms de promedio y 109
ms en el percentil 99**, con lo cual la proyección que cuida la ronda
siguiente (`ROUND_COST`) la rechaza siempre. Sobre 174 turnos reales:

| Presupuesto | Promedio | p99 | Profundidad alcanzada |
| --- | --- | --- | --- |
| 0,12 s (el de siempre) | 31 ms | 110 ms | **base ×150**, +1 ×22, +2 ×2 |
| 0,5 s | 204 ms | 378 ms | +1 ×163, +2 ×9, +3 ×2 |

O sea que en el 86% de los turnos el bot juega la búsqueda base y nada más.
Parecía el agujero: v8 triplicó el área del tablero y apagó el ahondamiento
sin que nadie lo notara.

**No gana.** `patient` (0,5 s) contra `shallow` (0,12 s), mismo código y sólo
este número distinto, 30 partidas: **43,3%**, margen +252, comida 13,8 contra
13,7 y pickups 7,0 contra 6,6. Las dos juegan casi igual y la profunda no está
adelante.

La lectura más probable es la que ya justifica `MAX_ROUNDS = 3`: la hoja se
ajustó para juzgar posiciones a tres plies, y pedirle una docena de jugadas más
allá le agrega error más rápido de lo que la profundidad le saca. En un tablero
grande, con más futuro por delante, eso llega antes.

Así que el presupuesto se queda en 0,12, y de paso no hay que adivinar cuál es
el límite real del servidor —que sigue sin conocerse; en los seis logs v8 se
mandaron 200 de 200 jugadas y ningún hueco de `remaining_moves` fue distinto
de 2—.

### Dónde se perdían las mordidas

El hueco que quedó abierto la vuelta pasada —**mordidas 41 contra 59** en las
cinco partidas del 17/10, todas derrotas contra `rivaluno`— resultó tener
una respuesta bastante nítida, y no estaba donde se la buscaba.

Lo que **no** era, medido antes de encontrarlo:

| | Nosotros | Ellos |
| --- | --- | --- |
| Territorio disputado (mediana) | 50,4% | 49,6% |
| Acercarse al dígito comestible | 70,3% | 70,0% |
| Distancia al dígito (mediana) | 8 | 7 |
| Puntos **por mordida** | 2663 | 2586 |

O sea: el tablero está repartido en partes iguales, las dos serpientes
persiguen el dígito con la misma insistencia, y cuando mordemos cobramos
*más* que ellos. El multiplicador no era el problema y los pickups tampoco —
todo el hueco de comida es **cuántas veces mordemos**.

Cada dígito de la ventana es una carrera que gana uno solo. Partiendo las 99
carreras por quién arranca más cerca:

| Arrancamos | Carreras | Ganadas | |
| --- | --- | --- | --- |
| adelante | 39 | 33 | **85%** |
| parejos | 3 | 2 | 67% |
| atrás | 57 | 6 | **11%** |

**Corremos bien.** 85% de conversión cuando arrancamos adelante es mejor de
lo que haría falta. Lo que falla es que arrancamos atrás en 57 de 99.

#### La carrera estaba leída con una regla de otro tablero

`RACE_SOFTNESS` decide qué tan terminante es la diferencia de distancias. Era
0,7, ajustado cuando un tablero medía 12 a 20 por lado. Contra las 99 carreras
reales:

| Ventaja de ellos | Carreras | Ganamos | Decía 0,7 |
| --- | --- | --- | --- |
| −4 | 32 | 3% | 0% |
| −2 | 15 | 0% | 3% |
| 0 | 3 | 67% | 33% |
| +2 | 4 | 75% | 89% |
| +4 | 28 | 86% | 99% |

Demasiado confiada en las dos puntas, y las puntas son donde están las
carreras: **60 de las 99 arrancaron con cuatro turnos o más de diferencia**.
Ahí 0,7 ya saturó, y lo que eso significa se ve mejor preguntando qué compra
un paso:

| Ventaja | 0,7: odds | gana un paso | 2,5: odds | gana un paso |
| --- | --- | --- | --- | --- |
| −6 | 0,0% | **+0,0%** | 6,9% | +3,1% |
| −4 | 0,2% | **+0,5%** | 14,2% | +5,6% |
| 0 | 32,9% | +34,3% | 45,0% | +10,0% |
| +4 | 99,3% | **+0,5%** | 80,2% | +5,6% |
| +6 | 100,0% | **+0,0%** | 90,0% | +3,1% |

Como `best_chain` mezcla `odds * gano + (1 − odds) * pierdo`, una `odds`
saturada no aporta **ningún gradiente**: acercarse un paso al dígito no cambia
el término, y el bot deja de distinguir la jugada que gana la carrera de la
que no. En un tablero de 15x15 casi todas las carreras caían en la zona
sensible del medio; en uno de 28x29 casi ninguna.

2,5 es el ajuste por mínimos cuadrados sobre esas 99 carreras (Brier 0,115
contra 0,130), y la forma que da es la que corresponde a un tablero grande:
con tres a cinco copias de cada dígito, una pared, dos serpientes y
cuatrocientas jugadas, cuatro turnos de ventaja valen seis a uno y no noventa
y nueve a uno.

#### Y sin embargo no cambia casi nada

Hay que decirlo con todas las letras, porque el razonamiento de arriba es
convincente y **el que lo escribió se pasó de confiado**: con 0,7 y con 2,5 el
bot elige **la misma jugada el 97,6% de los turnos** reales. Sobre 170 turnos
de los logs difieren en cuatro.

El argumento del gradiente es cierto sobre el término de `odds` aislado y
falso sobre la decisión. `odds` sólo pondera dos cadenas, `gano` y `pierdo`,
y las dos suelen parecerse lo bastante como para que mover el peso rara vez
dé vuelta cuál de las cuatro jugadas gana. El gradiente por el que el bot
realmente se guía sale de otro lado: del descuento adentro de cada cadena, del
territorio y del espacio.

Así que el A/B contra `sharp-race` (0,7) da lo que tiene que dar, y eso no es
ruido: es que casi no hay nada que medir.

| Semilla | Partidas | Victorias | Margen | Comida | Pickups |
| --- | --- | --- | --- | --- | --- |
| 1000 | 40 | 42,5% | −1868 | 13,7 vs 13,8 | 6,7 vs 6,8 |
| 2000 | 40 | 60,0% | +4231 | 14,6 vs 15,2 | 6,9 vs 6,4 |
| 3000 | 40 | 57,5% | −1555 | 12,9 vs 14,0 | 6,8 vs 6,4 |
| **promedio** | **120** | **53,3%** | **+269** | 13,7 vs 14,3 | 6,8 vs 6,5 |

53,3% sobre 120 partidas está a dos tercios de un error estándar del 50%, y el
margen promedio es cero. La comida incluso baja un poco en las tres semillas. Se deja 2,5 igual: 0,7 nunca
se barrió, era un número elegido para un tablero que ya no existe, y éste está
ajustado contra resultados reales. Pero es una corrección de calibración, **no
el arreglo** que haga ganar partidas.

### La línea de largada, y por qué no se arregla hedgeando

Sobre 163 carreras en las ocho partidas v8 registradas, **una carrera se
decide en la largada**: la que arrancamos más cerca la ganamos el 84% de las
veces y la que arrancamos más lejos, el 10%. Arrancamos atrás en 88 de 163.
El bot incluso rinde un poco por encima de sus largadas (71 ganadas contra 68
largadas en ventaja), así que lo que hay que mover no es cómo corre sino desde
dónde arranca.

Y la largada de la carrera por el dígito N+1 se corre mientras se disputa el
N, porque las copias de N+1 están en el tablero desde cuatro mordidas antes y
no se mueven. Ahí hay una diferencia clara de conducta:

| | Carreras | Nuestra distancia a N+1 | La de ellos |
| --- | --- | --- | --- |
| arrancamos adelante (ganamos 84%) | 68 | **+1,0** | **−2,0** |
| arrancamos atrás (ganamos 10%) | 88 | −1,0 | +0,0 |

**Ganar una carrera nos cuesta tres pasos de la siguiente; perder una nos gana
uno.** Ellos se posicionan para el próximo dígito y nosotros no.

La causa es exacta y es deliberada: `_Runner.earliest` tope la llegada en
`max(llegada, comestible_desde + 1)`, así que acercarse a un dígito que
todavía no es comestible **no cambia su valor en nada**. Eso es lo que
`EARLY_ARRIVAL_CREDIT` devuelve, y ya se había medido bajo v5 con malos
resultados (6,2 → 4,8 mordidas, muertes 19 → 32).

Se volvió a medir bajo v8, porque las condiciones cambiaron —v6 puso de tres a
cinco copias de cada dígito, así que ya no hay una celda única donde
acampar— y da lo mismo:

| Brazo | Semilla 1000 | Semilla 2000 | Promedio (80) | Comida |
| --- | --- | --- | --- | --- |
| crédito 0,10 | 45,0% | 62,5% | 53,8% | 13,8 vs 13,9 |
| crédito 0,25 | 42,5% | 47,5% | **45,0%** | **13,3 vs 14,6** |

El 0,10 es ruido y se sabía de antes de correrlo: cambia la jugada en el 4,5%
de los turnos reales y sólo 2 de esas 9 diferencias van hacia el dígito
siguiente. El 0,25 sí hace algo —cambia el 9,0% de las jugadas, la mitad hacia
N+1— y lo que hace es **comer menos en las dos semillas**, que es exactamente
la firma del fracaso de v5.

La aritmética dice por qué no puede salir bien. El balde de "arrancamos
adelante" tiene 11 mordidas de margen (68 carreras al 84%) y el de "arrancamos
atrás" tiene 9 (88 al 10%). Hedgear mueve esfuerzo del primero al segundo:
gastar una carrera del 84% para mejorar una del 10% es mal negocio con
cualquier reglamento.

`EARLY_ARRIVAL_CREDIT` queda en **0,0**. Lo que cambia respecto de antes es que
ahora es una perilla medible con las dos mitades de la evidencia al lado, y no
sólo una advertencia.

### Lo que sigue abierto

Arrancamos atrás en **57 de 99** carreras, y una carrera que arranca atrás se
pierde el 89% de las veces. Con el territorio repartido 50/50 y las dos
serpientes acercándose al dígito al mismo ritmo, la pregunta es qué decide la
línea de largada — y la línea de largada de la carrera por el dígito N+1 se
juega mientras se corre la N, porque las copias de N+1 ya están en el tablero
desde cuatro mordidas antes.

Posicionarse para el dígito siguiente está medido y no sirve (ver arriba), y
buscar más profundo tampoco. Lo que queda sin tocar es **qué copia** del
dígito disputar: desde v6 hay de tres a cinco de cada uno y el modelo elige
siempre la más cercana, sin preguntarse cuál podemos ganar. Es la única parte
de la carrera que el bot no decide.

Y una nota de método que vale para cualquiera de esas pruebas: con 40
partidas por brazo el error estándar es de 8 puntos, más grande que todo lo
que se midió acá. Antes de gastar una tanda conviene preguntar cuánto cambia
la conducta —con el crédito 0,10 la respuesta era 4,5% de los turnos, y eso
ya decía que la tanda no iba a distinguir nada—.

### La estrella se corre, no se espera

Una `⭐` paga 100 × multiplicador al pisarla, igual que cualquier comida
suelta, y eso es lo de menos. Lo que compra son **50 turnos en los que nada
del tablero puede cobrarnos un punto** ([reglas-del-juego.md](reglas-del-juego.md#v10-la-estrella)):
ni un choque, ni una bomba, ni un dígito equivocado.

Tasarla sólo por los 100 sería la piedra con la que este archivo ya tropezó
cuatro veces —un término que cobra el evento inmediato e ignora el futuro que
decide—, así que `_star_value` tiene las mismas dos mitades que el
multiplicador y por el mismo motivo:

- **`_held_cover`** vale lo que ahorran los turnos que ya tenemos, y **resta
  los de ellos**. Un rival invencible no es sólo intocable: embestirnos le
  corta la cola a nuestra serpiente gratis, una y otra vez, mientras le dure.
  Su cobertura es problema nuestro tanto como la nuestra es problema suyo.
- **`_nearest_star`** tasa la estrella que alcancemos primero, descontada por
  distancia, y **cede una sola** —la que ellos alcanzan antes—, por la misma
  razón que con los pickups: una serpiente sólo puede estar en un lugar. En el
  frenesí hay diez y ceder una no cuesta nada.

Qué vale un turno de cobertura: lo que ahorra, y lo que ahorra es el choque
que habríamos tenido. Los logs dan alrededor de **un choque por lado cada 200
jugadas**, así que un turno vale `choque / 200` y los cincuenta valen
`choque / 4`. Con 20.000 en el marcador eso es unos 5.000 puntos — vale la
pena ir a buscarla y no vale la pena cruzar el tablero por ella, que es
exactamente donde debería quedar.

Y lo que cambia de fondo: con una estrella adentro, `_crash_score` pasa de
cobrar el marcador entero a cobrar **un turno**. Durante cincuenta jugadas el
bot deja de ser un animal que esquiva y puede meterse donde no entraría —
incluso encima del rival, que es la única forma de cortar a uno invencible.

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
| **Rechazar un dígito barato para llegar primero al siguiente** | Sin efecto y con un costo chico: ver abajo |

### Rechazar dígitos baratos

Como el ciclo es compartido, comer un dígito le entrega al rival el más caro
que viene atrás, y once partidas registradas muestran al bot del lado
equivocado de eso: 57% de sus mordiscos en dígitos 1-4 contra el 50% del
rival, y 428 puntos por mordisco contra 465. La idea, entonces: dejar pasar un
dígito barato que ganaríamos, para llegar primeros al siguiente.

Se implementó —valuando la concesión como certeza contra la carrera
ponderada— y se midió de tres maneras, todas negativas:

| Medición | Resultado |
| --- | --- |
| Jugadas que cambia sobre los tableros registrados | 9 de 1342 (0,67%), todas con el dígito a 8-15 pasos |
| Auto-juego, 400 partidas, contra una copia sin la regla | 51,0% — el espejo mide 51,2% |
| Contra el anterior, 200 partidas | 72,2% con margen 60 y con margen 0, contra 74,0% sin la regla |

La razón es estructural y conviene entenderla antes de volver a intentarlo.
Rechazar sólo paga si el rival toma el dígito **pronto** —si no, toda la
corrida de atrás se descuenta hasta desaparecer— y una serpiente que lo toma
pronto es una que nos iba a ganar la carrera, caso que la mezcla ponderada ya
resuelve mandándonos al dígito siguiente. "Ganaríamos esta carrera pero
conviene no correrla" exige que el rival esté cerca del dígito y a la vez sea
más lento que nosotros, que es casi una contradicción. La mezcla ya hacía el
trabajo.

Y el diagnóstico de fondo no era ése: la diferencia real en los logs no es el
valor por mordisco (428 contra 465, un 8%) sino la **cantidad** de mordiscos
(60 contra 72, un 20% menos). Rechazar dígitos come todavía menos seguido.

## El cubo de v11

En el cubo no corre la búsqueda a tres plies: supone que se ve todo el tablero,
y ahora se ve cerca de una celda de cada siete. Cuando el payload trae un cubo,
`bot.tactics` le pasa el turno entero a
[`bot/cube_strategy.py`](../bot/cube_strategy.py), que hace tres cosas:

1. **Recordar** ([`game/cube_memory.py`](../game/cube_memory.py)). Guarda lo que
   vio y lo borra cuando vuelve a mirar y no está. Sigue su propio cuerpo jugada
   a jugada, porque los planos no lo muestran entero, y deduce el dígito buscado
   de lo que come cada uno. Las paredes y el rival se olvidan a los pocos turnos.
2. **Medir caminos** ([`game/cube_paths.py`](../game/cube_paths.py)). Una sola
   inundación da la distancia a cada celda y con qué jugadas se puede empezar.
3. **Ponerle precio a cada una de las seis jugadas**: la mejor cadena de hasta
   cuatro premios que empieza por ahí, menos lo que puede costar.

En el costo entra algo nuevo: el **riesgo de una bomba que nunca vimos**. Cada
celda desconocida al alcance suma una probabilidad chica de perder el puntaje.
Lo ya visto no suma, y el entorno de cualquier comida tampoco, porque las
reglas nunca ponen comida cerca de una bomba.

### Lo que midió

Contra variantes del mismo bot, en `training.cube_arena`:

| Rival | Partidas | Ganadas | Margen por partida |
| --- | --- | --- | --- |
| `flat`, que sólo usa su nivel | 16 | 16 | +65956 |
| `amnesiac`, sin memoria | 28 | 24 | +17276 |
| `one-stop`, que planea un premio | 16 | 7 | +1126 |

La memoria es lo que hace la diferencia. Planear cuatro premios en vez de uno no
mostró ninguna, y tampoco cambiar el descuento por distancia o el valor de la
`X`. Desviarse para ver planos nuevos ganó 28 de 68: no alcanza para decir que
perjudica, pero tampoco hay motivo para hacerlo, así que quedó como desempate.

Las filas `flat`, `one-stop` y 16 de las 28 de `amnesiac` se midieron cuando
todavía se desviaba para explorar.

### Lo que no hace

No simula la respuesta del rival, que casi nunca está a la vista, ni intenta
encerrarlo. Y todas estas mediciones son contra variantes propias: todavía no
jugó en v11 contra otros bots.
