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
  entre 20 y 30 desde v8 (12 y 20 antes, se agrandó para dejar lugar alrededor
  de las bombas), y no necesariamente cuadrado (`15x18` es tan válido como
  `15x15`). Nada en el código asume una medida fija.
- `' '` celda vacía.
- `'1'`..`'9'` comida. Siempre hay **5 valores distintos**, y no cualesquiera
  cinco; desde v6 cada uno aparece **repetido 3 a 5 veces**, así que las celdas
  de comida son muchas más que cinco. Ver
  [el ciclo de dígitos](#el-ciclo-de-dígitos) más abajo.
- `'Ⓐ'`/`'Ⓑ'` comida de cola, desde v7: la letra del círculo dice quién puede
  comerla. Puede no haber ninguna.
- `'⭐'` la estrella, desde v10: una sola por vez, y diez a la vez en las
  últimas 100 jugadas.
- `'*'` comida de disparo, desde v9: lo que queda de una serpiente a la que
  le dispararon. **La come cualquiera de las dos**, que es lo que la distingue
  de la cola.
- `'💣'`/`'🧨'` bombas de proximidad, desde v8: **siempre 2 grandes y 5
  chicas**, hasta que desaparecen pasada la ronda 150.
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

### v6: cada dígito, repetido

Desde el **30/09/2026** cada uno de los cinco valores de la ventana está en el
tablero **3 a 5 veces** en vez de una, justamente para que nadie pueda
sentarse encima de la única copia del dígito servido.

El orden no cambió: se come el dígito que toca, cualquiera de sus copias.
Paga `dígito × 100 × multiplicador` **una sola vez** y hace crecer una sola
celda, por la copia que se mordió. Y lo importante para simular: comerlo
**borra todas las demás copias de ese dígito**, y el valor que sigue aparece
con sus propias 3 a 5 copias. O sea que sólo una copia de cada dígito vale
puntos nunca.

Un dígito equivocado sigue costando −500, y ahí sí se consume sólo la copia
tocada y reaparece otra del mismo valor.

Como el tablero siempre tiene los próximos cinco valores que vamos a
necesitar, en orden, nunca hay una posición trabada: es una carrera pura. El parseo y el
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

`remaining_moves` arranca en 400 (300 hasta v6) y baja de a **uno por
jugada**, no por ronda: A juega en 400, B en 399, A en 398, y así hasta
agotarlo. Cada lado hace 200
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
| Primer choque | el puntaje pasa a 0 (−500 si ya era ≤ 0) | no |
| Choques siguientes | −500 | no |
| Que choque el rival | nada; se sueltan las celdas de su cola | — |
| Comer comida de cola `Ⓐ`/`Ⓑ` | +100 | **sí** |
| Comer comida de disparo `*` | +100 | **sí** |
| Comer una `⭐` | +100, y 50 turnos de invencibilidad | **sí** |
| Cualquier castigo, siendo invencible | 0 | — |
| Disparar (acierte o no) | −5000 | no |
| Disparar con menos de 5000 | −500, no sale el tiro | no |
| Que explote una bomba debajo nuestro | el puntaje pasa a 0 (−500 si ya era ≤ 0) | no |

Hasta v6 morir movía el marcador 1500 puntos y terminaba la partida, y eso
dominaba todo lo demás. v7 lo borró: ver
[v7: chocar ya no termina la partida](#v7-chocar-ya-no-termina-la-partida) más
abajo, que es la sección que hay que leer antes que ninguna otra de esta
página. El +1 por turno sigue siendo ruido: 200 puntos en toda la partida.

Gana quien tenga **más puntos** cuando la partida termina, que desde v7 es
cuando se agotan las 400 jugadas o cuando alguien cae por debajo de −2500.

(El −500 propio y el +1000 al sobreviviente de las reglas viejas quedaron
confirmados jugada por jugada en su momento: en las diez muertes propias de
`logs/training data` el margen se movió exactamente −1500 y en las veinte
ajenas exactamente +1501. Ya no aplican.)

### v7: chocar ya no termina la partida

Es el cambio más grande que tuvieron estas reglas, y da vuelta la premisa
sobre la que estaba construido todo el bot. Desde el **7/10/2026**, chocar
—contra el propio cuerpo, contra el borde, contra un `#` o contra el rival—
**no termina el juego**. En su lugar:

- La serpiente **no se mueve**: se queda donde estaba, como pasaba con el `#`.
  Y el `#` dejó de ser un caso aparte: las cuatro formas de chocar hacen
  exactamente lo mismo.
- **Pierde la cola.** Conserva sus primeras 3 celdas (cabeza y dos más) y todo
  el resto se convierte en comida **para el rival**. Una serpiente de 3 celdas
  no pierde nada.
- **El primer choque pone el puntaje en 0.** Los siguientes cuestan −500. Si
  al primer choque el puntaje ya es 0 o negativo, se cobran los −500 igual:
  chocar nunca sirve para limpiar una deuda, y ese primer choque se gasta lo
  mismo.
- **El rival no cobra nada.** No hay +1000. Lo que gana es la cola, y la tiene
  que ir a buscar.
- Caer por debajo de **−2500** sí termina la partida, y la pierde quien llegó
  ahí.

La partida dura **400 jugadas, 200 por lado**, en vez de 300.

#### La comida de cola

Las celdas que se sueltan al chocar se dibujan con la letra de quien **puede**
comerlas, en un círculo: `Ⓐ` (U+24B6) sólo la come A, `Ⓑ` (U+24B7) sólo la
come B. O sea que tu choque alimenta al rival, nunca a vos.

- Comerla paga **+100 × tu multiplicador** y hace crecer una celda.
- Se come **en cualquier orden y en cualquier momento**: no es parte del ciclo
  de dígitos, así que no hay multa por el orden.
- **No se repone** una vez comida.
- La serpiente que la soltó **puede pisarla**: la celda se limpia, sin puntos
  y sin crecer. Es la única forma de negársela al rival.

En el JSON llegan como `"Ⓐ"` / `"Ⓑ"`, un carácter cada una. En
Python `list(fila)` y `fila[i]` funcionan sin más; lo dice la página de reglas
porque en otros lenguajes indexar bytes las parte en tres.

#### Lo que esto deshace

Hubo una táctica en este bot, `CloseOutStrategy`, que ganaba partidas
chocando a propósito: una muerte cortaba el juego y movía el marcador 1500,
así que una ventaja mayor que eso ya era una victoria y lo más barato era
cobrarla. **v7 le sacó las tres patas**: no corta nada, no le paga nada al
rival, y encima nos vacía el puntaje la primera vez. Pasó de ser la mejor
jugada del tablero a la peor, y la táctica se borró en vez de apagarse.

Lo que la reemplaza como modelo de riesgo está en
[`game/crash.py`](../game/crash.py): un choque ya no cuesta un número fijo,
cuesta *nuestro puntaje* si es el primero y 500 si no, más la cola entregada a
100 la celda por **el multiplicador de ellos**. Con tres celdas y nada en el
marcador es casi gratis; largos y ganando, es la partida.

### v8: bombas de proximidad

Desde el **14/10/2026** el tablero tiene **2 bombas grandes `💣` y 5 chicas
`🧨`**, y es la primera amenaza acá que se dispara **sin tocarla**.

- Explota cuando una **cabeza termina su jugada** dentro de su alcance: 2
  celdas o menos para una `💣`, 1 o menos para una `🧨`.
- La distancia es la del rey —`max(|Δfila|, |Δcol|)`, las diagonales cuentan
  uno—, así que la zona es un **cuadrado de 5×5** alrededor de una `💣` y de
  **3×3** alrededor de una `🧨`.
- Explotar **pone el puntaje en 0**; si ya era 0 o negativo, son −500. **Dos
  bombas a la vez cuentan una sola vez.**
- **La jugada igual pasa**: la serpiente se mueve, come lo que hubiera en la
  celda, conserva la cola. **Una explosión no es un choque**: no gasta el
  primer choque, no suelta nada y no frena a nadie.
- La que explotó desaparece y aparece otra del mismo tamaño en otro lado,
  nunca al alcance de ninguna de las dos cabezas.
- **Sólo la cabeza las dispara.** El cuerpo va por donde la cabeza ya pasó.
- Pasada la **ronda 150** —con 100 jugadas en el reloj— **desaparecen todas
  para siempre**: el final de la partida se juega limpio.

Y lo que las vuelve manejables en vez de una ruleta: **nunca hay nada
comestible adentro de una zona.** El servidor no pone comida ni `X` al alcance
de una bomba, ni una bomba al alcance de comida o de una `X`, y las celdas de
cola que caerían adentro de una zona directamente se esfuman. O sea que
**nunca hay un motivo para entrar**: todo lo que hay que comer se come desde
afuera, y esquivarlas no cuesta un punto.

Por eso [`game/safety.py`](../game/safety.py) las trata como a un dígito
equivocado: tachadas de las jugadas que vale la pena jugar, pero sólo mientras
quede algo que jugar. Acorralados entre una zona y un choque, la zona suele
ser lo barato: cuesta el puntaje y nada más, donde un choque cuesta el puntaje
*y* la cola *y* la jugada.

Un detalle de parseo: `💣` y `🧨` están **fuera del BMP**, así que en
JavaScript, Java y C# cuentan como dos unidades y corren todas las columnas
que siguen. En Python `list(fila)` y `fila[i]` indexan por code point y no hay
nada que hacer. Lo que sí hubo que arreglar es **escribir los logs en utf-8**:
el default de Windows es cp1252, que no puede codificar ni `Ⓐ` ni `💣`, y la
partida se perdía al guardarla en vez de guardarse.

### v9: disparar

Desde el **21/10/2026** un turno puede ser otra cosa: `{"action": "shoot",
"data": {"direction": ...}}` en lugar de `move`. La serpiente **no se mueve** y
el disparo sale de su cabeza en línea recta.

- **Cuesta 5000 puntos, acierte o no**, y hacen falta al menos 5000 para
  dispararlo. Con menos no sale y el turno es una acción inválida (−500).
- Pasa por encima del cuerpo propio, de la comida, de las `X` y de las bombas
  —no las detona— y **se frena** en el borde, en un `#` (las paredes son
  cobertura) o en la primera celda del rival.
- Un impacto **corta al rival desde la celda tocada hasta la cola**. Pegarle a
  la cabeza lo deja con la cabeza sola. Nunca puede pegarle al que dispara.
- Las celdas cortadas se vuelven `*` que **come cualquiera de los dos**, en
  cualquier orden: +100 × el multiplicador del que come, y crece una celda. No
  es parte del ciclo de dígitos y no se repone. Las que caen dentro de la zona
  de una bomba directamente se esfuman.
- **Al que le disparan no pierde un punto.** No es un choque: no le vacía el
  marcador, no le cobra 500 y no le gasta el primer choque. Pierde largo y
  nada más.

#### Por qué casi nunca conviene

La aritmética está en [`game/shooting.py`](../game/shooting.py) y es cruda. Un
disparo se paga solo si ganamos la carrera por `5000 / (100 × multiplicador)`
celdas:

| Multiplicador | Celdas que hay que ganar |
| --- | --- |
| x1 | 50 |
| x3 | 16,7 |
| x7 | 7,1 |
| x12 | 4,2 |

A multiplicador bajo es imposible —son más celdas de las que tiene una
serpiente—. Y lo que lo hunde incluso arriba es la geometría: **la comida que
hace el disparo queda pegada al rival**, porque era su cuerpo. Cortar mucho
obliga a pegarle cerca de la cabeza, y ahí su cabeza queda al lado del botín;
pegarle lejos de la cabeza corta poco. `our_share` cuenta sólo las celdas a
las que llegaríamos antes que él, y suele dar cero.

Encima el turno se pierde, y estas partidas se deciden en la carrera por los
dígitos.

Medido: con `SHOT_MARGIN` en 2000 el bot dispara en **7 de 40** partidas, y en
**ninguna de las 7** cambia el resultado (medición pareada con
`--fixed-depth`, ver [entrenamiento.md](entrenamiento.md#medir-en-pares-no-cara-a-cara)).
O sea que el umbral lo deja raro e inofensivo, que es lo que corresponde a una
jugada cuyo costo es seguro y cuyo premio comparte con el rival. Queda
encendido porque la cuenta de `shot_payoff` es correcta y sólo dispara cuando
da claramente positiva, no porque se haya demostrado que gane nada.

### v10: la estrella

Desde el **28/10/2026** aparece de vez en cuando una `⭐`. Comerla —pisarla—
paga como cualquier comida suelta (+100 × multiplicador, crece una celda,
fuera del ciclo de dígitos) y deja a la serpiente **invencible por sus
próximos 50 turnos**. Comer otra mientras dura **reinicia la cuenta en 50**, no
la suma. El payload trae lo que queda en `invincible_1` / `invincible_2`, y
**cada turno propio descuenta uno**, se haya gastado en moverse, disparar, una
acción inválida o un timeout.

#### La parte peligrosa: la serpiente se dibuja al revés

Mientras es invencible, **la cabeza va en minúscula y el cuerpo en mayúscula**.
La página lo dice con todas las letras: hay que encontrar la cabeza por la
caja **y** por `invincible_N`, no por la caja sola.

No falla ruidosamente. Leer una serpiente invertida a la vieja usanza devuelve
una celda **del cuerpo** donde debería ir la cabeza —la primera en orden de
lectura— y a partir de ahí toda distancia, toda jugada segura y todo chequeo
de trampa se calcula desde una celda donde la cabeza no está. Por eso el flag
viaja desde `game.state.TurnState` hasta [`game/snake.py`](../game/snake.py), y
hay un test que fija justamente que el lector viejo elige mal.

#### Lo que compra

No son los puntos. Es que **nada cuesta nada**:

- Chocar contra el borde, un `#` o el propio cuerpo deja a la serpiente donde
  estaba y nada más: sin −500, sin vaciar el marcador, sin soltar la cola, y
  **no gasta el primer choque** (el caro).
- Las bombas explotan igual al acercarse, pero no cobran.
- Un dígito equivocado no cuesta, y hace crecer igual.
- Una acción inválida no cuesta. Diez timeouts siguen perdiendo la partida.
- **Un disparo sigue costando 5000**: eso es gastar, no perder.

Y una cosa más, que no es defensa: **embestir al rival lo corta como un
disparo, gratis** — desde la celda tocada hasta la cola, y esas celdas quedan
como `*` que come cualquiera. Nos quedamos en el lugar y el rival no pierde un
punto. Funciona **incluso si el rival también es invencible**, y es la única
forma de cortar a uno: un *disparo* contra un invencible se frena y no corta
nada, y el que disparó igual paga los 5000.

#### Dónde aparece, que es lo que decide quién la agarra

Nunca hay más de una. La primera después de la ronda 20; mientras alguien es
invencible no hay ninguna, y cuando se le acaban los 50 turnos la siguiente
llega 20 rondas después. Se pone en una celda libre **a la misma distancia de
las dos cabezas** (Manhattan, ignorando obstáculos), lo más cerca que el
tablero permita, y nunca dentro de la zona de una bomba.

O sea que **es una carrera empatada por construcción**: la gana el que se
compromete primero, y el que duda regaló 50 turnos.

Un detalle de aritmética que el código tuvo que resolver: el empate exacto
**no siempre existe**. Una celda equidista de las dos cabezas sólo si
`(fila + columna)` tiene la misma paridad en las dos, y la posición inicial a
menudo no la tiene. `fair_cells` lee "lo más cerca que el tablero permita"
como: primero el menor desequilibrio disponible, después la menor distancia.
Con paridades iguales eso da el empate exacto; con las otras, un paso de
ventaja, que es lo mínimo que el tablero ofrece.

#### Frenesí

Cuando `remaining_moves` llega a 100 —la misma jugada en que se van las
bombas— el tablero se llena de **10 estrellas**, y cada una se repone apenas
alguien la come, hasta el final. Las dos serpientes pueden ser invencibles a
la vez, y **dos invencibles se cortan entre sí**.

### v11: el cubo

Desde el 4 de noviembre de 2026 el tablero es un cubo fijo de **20×20×20**.
Una celda es `(nivel, fila, columna)` y el nivel 0 es el de arriba. Todo lo
anterior sigue valiendo, con un eje más:

- Hay dos direcciones nuevas: `ascend` (un nivel menos) y `descend` (un nivel
  más). También se puede disparar hacia ellas. Salir por cualquiera de las seis
  caras es chocar.
- **Sólo se ven tres planos**, los que pasan por nuestra cabeza:

  | Campo | Qué muestra | Línea × carácter |
  | --- | --- | --- |
  | `board_z` | nuestro nivel, desde arriba | fila × columna |
  | `board_y` | nuestra fila, de frente | nivel × columna |
  | `board_x` | nuestra columna, de costado | nivel × fila |

  `head` da la posición de la cabeza y `levels`, `rows` y `cols`, la medida.
  Lo que no está en esos planos no viene en ningún campo.
- Las paredes son placas cuadradas de lado impar, de 3 a 11, que pierden el
  anillo exterior en cada ronda.
- Las bombas alcanzan también a los niveles vecinos: 5×5×5 la grande, 3×3×3 la
  chica. **Una puede explotar sin haber estado nunca a la vista.**
- La estrella aparece a la misma distancia de las dos cabezas, en una celda que
  ambas ven.
- Cantidades: cada dígito 10 a 15 veces, 6 `X`, 6 `💣`, 15 `🧨` y 30 estrellas
  en el frenesí.

La lectura está en [`game/cube.py`](../game/cube.py). Cómo se juega, en
[algoritmo.md](algoritmo.md#el-cubo-de-v11).

## Muerte y choque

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

`direction` es una de `up`, `down`, `left`, `right` y, desde v11, `ascend` y
`descend`.

**No existe una acción para rechazar un desafío.** Lo único que se puede
hacer es no responder: el rival ve que expira. Por eso el filtro de
[`bot/matchmaking.py`](../bot/matchmaking.py) “rechaza” quedándose callado.

El `turn_token` de cada `your_turn` hay que devolverlo tal cual en el `move`
de ese turno.

### Ejemplo de un turno

```json
< {"event": "your_turn", "data": {"board": "...", "remaining_moves": 400,
   "board_size": "15x18", "side": "A", "player_1": "beto@x.com", "score_1": 0,
   "player_2": "ana@x.com", "score_2": 0,
   "multiplier_1": 1, "multiplier_2": 1,
   "turn_token": "t_01", "game_id": "g_9f"}}

> {"action": "move", "data": {"game_id": "g_9f",
   "turn_token": "t_01", "direction": "right"}}
```

`game.state.TurnState` es la vista tipada de ese `data`.
