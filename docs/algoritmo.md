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
| 0 | `CloseOutStrategy` | Vamos ganando por más de 1500 |
| 1 | `EscapeStrategy` | `immediate_danger` o `i_am_trappable` |
| 2 | `AttackStrategy` | `opponent_trappable`, o el score de ataque llega a `attack_threshold` (1.0) |
| 3 | `AggressiveStrategy` | El score llega a `aggressive_threshold` (1.0) |
| 4 | `FoodStrategy` | Hay comida alcanzable (`food_threshold` es 0.0) |
| 5 | `SurvivalStrategy` | `board_crowded` |
| 6 | `TerritoryStrategy` | Por defecto |

Que escapar vaya antes que atacar es deliberado: un score de ataque de 0.95
con `immediate_danger=True` igual escapa. Y que cerrar la partida vaya antes
que escapar también: si la partida ya está ganada no queda nada de qué
escapar.

En la práctica, midiendo sobre partidas simuladas, **el 98% de los turnos
caen en `FoodStrategy`**. Las demás tácticas son casos de borde, y eso está
bien: son las que evitan los desastres.

### Cerrar la partida

La táctica 0 es la única que no mira el tablero: mira el marcador. Morir
**termina la partida en el acto** —las 36 muertes registradas son, las 36, el
último evento de su archivo, con `remaining_moves` todavía en los cientos— y
mueve el margen 1500 puntos. O sea que una ventaja de más de 1500 ya es una
partida ganada, y la jugada que la cobra es la que nos mata.

Es como gana `rivaluno`, y hasta donde muestran los logs no gana de
ninguna otra manera: en las **veinte** partidas que nos sacó muriéndose iba
ganando por entre 1597 y 3154, y en las veinte tenía jugada legal disponible.
Diez de esas veinte son los logs nuevos de `logs/training data`.

Nosotros no lo hicimos nunca. En **52 de las 108** partidas de
`logs/training data` nuestra ventaja pasó los 1500 en algún momento y seguimos
jugando hasta perderla, algunas desde alturas absurdas: +17550, +16894,
+14797. No son partidas que se nos escaparon por poco, son partidas
terminadas que devolvimos.

Contando sobre las 281 partidas registradas, y con la salvedad grande de que
es un contrafáctico —los dos bots jugarían distinto— la aritmética queda así:

| | Récord |
| --- | --- |
| Lo que pasó | 173-108, **61,6%** |
| Si sólo cerramos nosotros | 225-56, **80,1%** |
| Si cierran los dos (gana el primero que cruza) | 145-136, 51,6% |
| Si sólo cierran ellos | 122-159, **43,4%** |

La última fila es la que obliga: la regla no es sólo una oportunidad, es una
defensa. En 51 de nuestras 173 victorias el rival cruzó los 1500 antes que
nosotros y no lo cobró. El día que lo cobren, esas 51 son derrotas.

La forma de cobrarla es **darse la vuelta y chocar contra el propio cuerpo**.
La celda de atrás de la cabeza es el cuello: está siempre —un cuerpo es
contiguo, así que la celda que sigue a la cabeza la toca— y está ocupada por
definición, que es toda la regla que mata. No depende de dónde estemos parados
ni de lo que haga el rival.

Las otras tres maneras de morir son peores, cada una por su motivo, y quedan
sólo como reserva para una cabeza sin cuerpo detrás:

- **La punta de la propia cola** es la única celda del cuerpo que podría no
  matar: si el servidor permite seguir la celda que la cola libera en ese mismo
  turno —la duda que [reglas-del-juego.md](reglas-del-juego.md) deja abierta, y
  que 17.861 oportunidades registradas no resuelven— perderíamos la jugada
  justo en el momento en que la partida estaba ganada. Por eso apuntar "a la
  cola" tiene que querer decir el cuello: es el mismo cuerpo y sólo una de las
  dos es segura.
- **Salir del tablero** también mata, y era lo que este orden prefería antes,
  pero sólo está disponible pegados a un borde.
- **El cuerpo del rival** mata y necesita tenerlo al lado.
- El **`#` no es una forma de morir**: cobra 500 y deja la serpiente donde
  estaba, así que no puede terminar nada.

Los logs no pueden arbitrar el orden: el tablero del `game_over` muestra la
cabeza de la serpiente muerta exactamente donde la dejó el turno anterior, así
que ninguna de las 40 muertes registradas dice sobre qué celda se pisó. Se
apoya en la regla como la escribe
[reglas-del-juego.md](reglas-del-juego.md) y como la aplica
[`training/arena.py`](../training/arena.py): una cabeza sobre una celda ocupada
muere.

Sobre las **262 posiciones registradas** en las que nuestra ventaja pasó los
1500, el bot se da la vuelta contra su propio cuerpo en **las 262**, y en
ninguna cae sobre la punta de la cola.

Lo que cambia más allá de las victorias gratis: **la partida ya no se decide
en `remaining_moves == 0`**. Se decide en cuanto alguno saca 1500 de ventaja.
Es una carrera a un margen.

La táctica se puede apagar desde la pantalla inicial —la casilla *End the match
on a 1500-point lead*, ver [desarrollo.md](desarrollo.md#al-arrancar)— y con
ella apagada el bot juega cada partida hasta la última jugada. No es un modo de
depuración: son dos maneras distintas de jugar el mismo tablero, y la de abajo
es la que mide `blind` en todas las tablas de esta sección.

#### Lo que midió

Control: **el mismo bot con el cierre apagado** (`blind`, un
`close_out_cushion` inalcanzable), código idéntico y misma profundidad, ciego
nada más que a esta regla. Lados alternados.

| Rival | Partidas | Victorias | Margen | Comida | Muertes |
| --- | --- | --- | --- | --- | --- |
| `blind`, semilla 1000 | 20 | 95,0% | +614 | 3,3 vs 2,5 | 19 / 0 |
| `blind`, semilla 2000 | 100 | **82,0%** | **−1311** | 3,4 vs 3,2 | 83 / 3 |
| `tactical-closer`, semilla 1000 | 100 | 54,0% | +71 | 1,6 vs 1,6 | 53 / 47 |
| `greedy-closer`, semilla 1000 | 100 | 87,0% | +1169 | 1,6 vs 3,5 | 86 / 14 |

Y sobre los tableros reales: de las **52 posiciones registradas** en
`logs/training data` en las que nuestra ventaja pasó los 1500, el bot ahora
cierra la partida en **las 52**. Sobre 400 turnos muestreados por debajo de la
línea no elige una jugada mortal ni una vez.

Hay que leer la columna del margen con cuidado, porque **empeora a propósito**.
Cerrar cobra `ventaja − 1500`, que suele ser poca cosa; las partidas que
igual se pierden se pierden por mucho. O sea que el margen promedio baja
mientras las victorias suben 30 puntos. Si el campeonato se ordenara por
puntos y no por partidas ganadas, esta regla estaría mal; como se ordena por
partidas, es la jugada.

La fila del espejo es la tranquilizadora: contra una copia de sí mismo que
también cierra, el bot mide 54,0%, o sea nada —que es lo que tiene que medir
un espejo—. Las 53/47 muertes son las dos copias cobrando; el `food 1,6 vs
1,6` dice lo demás: **con los dos lados cerrando, la partida se acaba después
de un par de mordidas**. Lo que se juega ahora es la apertura.

La fila del `greedy-closer` contesta de paso una pregunta que abrían los logs
nuevos. Contra `rivaluno` nos llevamos 61 pickups contra 38 y 19 mordidas
contra 33, y perdimos las diez: parecía que el término de multiplicador estaba
inflado —un multiplicador se paga sobre las mordidas que vienen después, y una
partida que termina a los 1500 de margen tiene muchas menos de las que
`moves_left` promete—. Contra un `greedy` que también cierra pasa exactamente
lo mismo y ganamos 87 de 100: `food 1,6 vs 3,5`, `X 5,1 vs 0,3`. **El
multiplicador no es el camino lento a los 1500, es el rápido**, porque una
sola mordida a x5 ya cruza la línea. El peso se queda donde estaba; queda
`pickups-half` y `pickups-none` en el arena para barrerlo en serio, que es lo
que todavía falta.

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

### Lo que cuesta morir, y por qué no son 1500

`DEATH_SCORE = -1500` es lo que se mueve el marcador: 500 de multa y 1000 al
que sobrevive. Eso era **casi todo** el costo cuando una comida valía 100 —una
muerte eran quince comidas— y dejó de serlo con v4: a x10 una mordida paga
4550 y los 1500 son un tercio de una. Tasada así, la búsqueda cambia la vida
del bot por un dígito y **tiene razón en la cuenta**, porque nadie le está
cobrando la parte que importa: morir además entrega todas las mordidas que
faltaban.

Se ve en los replays. Las tres muertes que se miraron tienen la misma forma:
229, 230, 230, 229 celdas libres... y 1. El espacio no da ningún gradiente
hasta que ya es tarde, así que lo único que podía frenar al bot era que morir
costara lo que cuesta.

`_death_score` cobra el swing **más el resto de la partida**, con la misma
cuenta con la que `_remaining_food` tasa un escalón de multiplicador, y por
nuestro propio multiplicador. Se achica sola a medida que se acaba el juego,
que es lo correcto: morir en la última jugada sí cuesta nada más que 1500.

Medido contra `hungry`, 100 partidas por semilla, tres semillas, cambiando
sólo esto:

| | Victorias | Margen | **Muertes (nuestras/suyas)** | Comida |
| --- | --- | --- | --- | --- |
| `-1500` plano | 50 / 54 / 47% | -576 / +188 / -189 | **16/12, 25/8, 17/10** | 6,3 |
| Con el resto de la partida | 54 / 53 / 49% | +316 / +561 / -1538 | **4/1, 1/4, 7/5** | 7,2 |

**Nuestras muertes pasan de 58 a 12 sobre 300 partidas**, en las tres semillas,
y encima el bot come *más* (7,2 contra 6,3): no se volvió miedoso, dejó de
regalarse.

Contra los demás rivales, con control propio y dos semillas, pasa lo mismo y
con la misma limitación:

| Rival | Victorias | Margen | Muertes |
| --- | --- | --- | --- |
| `farmer` s700, plano | 93,3% | +16451 | 8 / 3 |
| `farmer` s700, nuevo | 93,3% | **+19889** | **3 / 3** |
| `blind` s1500, plano | 92,0% | +15412 | 3 / 7 |
| `blind` s1500, nuevo | 92,0% | +15850 | **0 / 2** |

Hay que decirlo con todas las letras: **el porcentaje de victorias no se
mueve.** Ni contra `hungry` (52,0% contra 50,3%, adentro del ruido), ni contra
`farmer`, ni contra `blind`, donde da idéntico. Lo que mejora —y mejora en las
seis comparaciones, sin una sola excepción— son las muertes, las mordidas y el
margen. El cambio se cobra en partidas que ya ganábamos, no dando vuelta las
que perdíamos.

Se queda igual, por dos razones: el `-1500` plano es **incorrecto** bajo v4 y
no un parámetro a gusto; y morir menos es condición para cualquier cosa que
venga después. Pero no es todavía el cambio que gana partidas.

Es la tercera vez que este archivo tropieza con la misma piedra: **un término
que tasa el evento inmediato e ignora el futuro que destruye**. Primero fue
acercarse a un pickup sin acreditar tenerlo, después ceder los dos pickups
cuando el rival sólo puede llevarse uno, y ahora cobrar la muerte al precio
del marcador y no al de la partida que queda.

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

#### Cuántas mordidas quedan de verdad

`moves_left` dejó de ser el horizonte el día que la partida empezó a
terminarse en un margen de 1500 puntos y no en `remaining_moves == 0` (ver
[Cerrar la partida](#cerrar-la-partida)). Un escalón de multiplicador se cobra
sobre las mordidas que vienen **después**, y si la partida se termina a las 60
jugadas no hay 150 por delante que multiplicar.

Las 13 partidas registradas el 26/09 —doce de ellas cerradas por el rival, ya
lo hacen `rivaluno` *y* `rivaldos`— lo dicen sin ambigüedad:

| | Nosotros | Ellos |
| --- | --- | --- |
| Mordidas | **6** | **32** |
| Puntos de comida | 4.500 | **32.600** |
| Pickups | **75** | 62 |
| Puntos de pickup | 3.750 | 3.100 |

785 jugadas propias, 60 por partida. **Tomamos más pickups que ellos y
comimos una quinta parte de los dígitos.** En 8 de las 13 el bot no sacó un
solo punto de comida, y una de ellas llegó a **x15 con cero puntos de
comida**: quince veces nada. Y nuestra ventaja no pasó de 1500 ni una vez
—máximo 753—, así que la regla de cierre nunca tuvo nada que cobrar.

La causa es aritmética. Con `moves_left = 140` el término tasaba un `X` encima
en 4.084 puntos, **el mismo número a x1 que a x8**, contra una mordida que paga
455 a x1. A x8 la mordida paga 3.640 y el pickup seguía valiendo más. Con esos
precios el bot hace exactamente lo que hizo.

Lo que la regla nueva rompió es la premisa que
[`game/search.py`](../game/search.py) tenía escrita con todas las letras: que
un escalón vale lo mismo desde cualquier altura, porque el multiplicador es
lineal y lo único que importa es cuánta partida queda. Sigue siendo lineal. Lo
que ya no es cierto es que la partida que queda no dependa del multiplicador:
**cuanto más alto, antes se llega a los 1500 y menos mordidas quedan para
multiplicar.** Los escalones se vuelven decrecientes.

`_moves_until_decided` es esa cuenta. A la tasa del propio término —una mordida
de `AVERAGE_BITE_POINTS` cada `TURNS_PER_BITE` jugadas, por el multiplicador de
cada lado— cuánto tarda cada uno en sacar los 1500 que faltan, y se toma el
menor de los dos (cualquiera puede terminarla) contra `moves_left`, que sigue
siendo techo. Al empezar la partida da 72 jugadas y no 150; a x5 da 14.

Los precios quedan así, todos en las unidades que suma `_terms` —o sea con
`PICKUP_WEIGHT` ya aplicado—, sobre un tablero abierto, empatados y con 140
jugadas por delante. "Pickup encima" es un `X` a cero pasos, sin descontar:

| Multiplicador | Horizonte | Escalón | Pickup encima | Mordida | Pickup, antes |
| --- | --- | --- | --- | --- | --- |
| x1 | 71,9 | 1031 | 1100 | 455 | 4084 |
| x2 | 36,0 | 344 | 412 | 910 | 4084 |
| x3 | 24,0 | 172 | 241 | 1365 | 4084 |
| x5 | 14,4 | 69 | 137 | 2275 | 4084 |
| x8 | 9,0 | 29 | 97 | 3640 | 4084 |

El primer pickup sigue valiendo más que una mordida, y tiene que ser así: a x1
un escalón multiplica toda la partida, y tasar los pickups en cero ya se midió
una vez y costó 2.404 puntos por partida. Del segundo en adelante gana el
dígito, cada vez por más.

Dos cosas que se cuidaron, porque son las dos formas de arruinar esto:

- **La promesa es la diferencia, no el valor.** `_pickup_value` promete
  `50 + (lo que valdría un escalón más − lo que vale el que tenemos)`, no
  `50 + un escalón`. Si prometiera el valor absoluto, a x5 pararse al lado
  valdría **más del triple** que tomarlo, y el bot volvería a dar vueltas
  alrededor de un `X` sin tocarlo — la piedra con la que este archivo ya
  tropezó tres veces.
  Tomándolo se cobra exactamente la promesa sin descontar, así que tomar
  siempre gana, y ahora **por construcción** y no porque el escalón sea
  constante.
- **`_death_score` no usa este horizonte.** Sigue con `moves_left`. Morir no
  cuesta "las mordidas que faltaban" sino la partida entera, y eso no se
  achica porque la partida termine antes; acortarlo ahí sería abaratar la
  muerte, que es justo lo que costó 58 muertes cada 300 partidas la última vez
  ([Lo que cuesta morir](#lo-que-cuesta-morir-y-por-qué-no-son-1500)).

El `lead` viaja en `Position` pero **no se actualiza ply a ply**, aunque la
búsqueda sabe perfectamente lo que paga cada jugada. Es a propósito: es un dato
de la partida, y mantenerlo quieto es lo que deja a `_held_multiplier` valiendo
el mismo número en todas las hojas, que es la propiedad que sostiene el punto
anterior.

##### Lo que midió

Control: **el mismo bot tasando contra `moves_left`** (`unbounded`), mismo
código, mismo cierre, ciego nada más que a esto.

| Rival | Partidas | Victorias | Margen | Comida | Pickups |
| --- | --- | --- | --- | --- | --- |
| `unbounded`, semilla 1000 | 100 | **67,0%** | +298 | **2,4 vs 1,2** | 4,0 vs 5,3 |
| `unbounded`, semilla 2000 | 100 | **60,0%** | +11 | **2,5 vs 1,4** | 3,6 vs 5,3 |
| `unbounded`, semilla 3000 | 100 | **61,0%** | +51 | **2,4 vs 1,4** | 3,6 vs 5,2 |
| **promedio** | 300 | **62,7%** | +120 | 2,4 vs 1,3 | 3,7 vs 5,3 |

Las columnas que importan son las dos últimas, y son iguales en las tres
semillas: comemos **casi el doble de dígitos** y tomamos **menos** pickups que
el control. Es el cambio de conducta que pedían los logs, y las victorias lo
siguen en las tres, sin una excepción.

El margen no dice gran cosa acá (+298, +11, +51) y es esperable: desde la regla
de cierre las victorias se cobran por poco y el margen dejó de ser la métrica
menos ruidosa que era. Las victorias son la métrica.

Una corrida previa de 12 partidas midió 75,0%, ocho puntos más que la de 100 de
la misma semilla. Queda anotada como recordatorio: doce partidas tienen un
error estándar de catorce puntos.

Y sobre los 784 turnos reales del 26/09, replayeados uno por uno: el bot nuevo
se acerca al dígito comestible el **69,8%** de las veces contra el 60,2% del
viejo, y se acerca a un pickup el 82,9% contra el 94,0%.

El costo por turno no se movió: 68,4 ms de promedio contra 69,0 ms del control
sobre esos mismos turnos.

##### Y que no rompió nada

El riesgo de este cambio es abaratar los pickups de más, que ya se midió una
vez y costó 2.404 puntos por partida. `farmer` es el rival que los disputa, así
que es ahí donde se vería:

| Rival | Partidas | Victorias | Margen | Comida | Pickups |
| --- | --- | --- | --- | --- | --- |
| `farmer`, semilla 1000 | 60 | **100%** | +1089 | 2,7 vs 1,0 | 4,6 vs 5,9 |
| `greedy`, semilla 1000 | 60 | 98,3% | +865 | 2,6 vs 2,7 | 2,9 vs 0,3 |

60-0 contra `farmer` **tomando menos pickups que él** (4,6 contra 5,9), que es
la prueba que había que pasar: el bot le cede pickups y le gana igual, porque
llega antes a los 1500. Contra `greedy` queda donde estaba.

Los márgenes de estas dos filas no son comparables con los de las mismas
partidas en [Dónde está el bot hoy](#dónde-está-el-bot-hoy) (+29869, +19889):
ésos se midieron antes de la regla de cierre, con partidas que llegaban al
final. Ahora se cobran a `ventaja − 1500` y son chicos por definición.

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
