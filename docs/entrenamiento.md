# Entrenamiento y medición

Este proyecto no entrena una red: ajusta heurísticas. La diferencia práctica
es que cada cambio hay que **medirlo**, porque la intuición sobre Snake falla
seguido y las diferencias reales son chicas.

## Los logs

Cada partida se guarda entera en `logs/`, con el mismo formato que el cliente
de referencia: una línea por mensaje, `<` para lo que llega del servidor y `>`
para lo que manda el bot.

```
< {"event": "your_turn", "data": {...}}
> {"action": "move", "data": {...}}
```

El nombre del archivo es
`game_<jugador1>_vs_<jugador2>_winner-<ganador>_<id>.log`.

[`history/game_history.py`](../history/game_history.py) separa las partidas
según el resultado, en **tres** carpetas:

- `logs/` — las que ganamos.
- `logs/training data/` — derrotas y empates reales, o sea partidas que
  terminaron y dicen algo sobre cómo juega el bot.
- `logs/aborted/` — partidas que el servidor cerró **sin ganador**: se cortó
  la conexión o las abandonó. No son derrotas.

Esa tercera carpeta existe por una lección cara. Antes todo lo que no fuera
victoria caía en `training data`, y en una sesión de 28 partidas eso dejó 17
partidas abortadas mezcladas con 3 derrotas reales. Leídas como derrotas
sugerían que el bot se moría cerca del turno 7; no se moría — había
contestado **todos** los turnos y seguía vivo en el tablero final de las 17.
El récord real de esa sesión era 8-2-1.

Quién es "nosotros" sale de `OUR_USERNAMES` en el `.env`, porque el bot puede
correr bajo distintas cuentas.

Un log alcanza para reconstruir todo: el tablero de cada turno, la jugada
propia, y por diferencia también la del rival.

## La arena

[`training/arena.py`](../training/arena.py) es una copia offline del servidor
con las reglas de [reglas-del-juego.md](reglas-del-juego.md). Sirve para
correr cientos de partidas entre dos estrategias en segundos, en vez de
discutir si un cambio es mejor.

Reparte el tablero como el servidor: cada lado entre 12 y 20, sorteado por
partida. Sobre 200 semillas salen 76 formas distintas y el 89% no son
cuadradas, así que una medición cubre tableros altos, anchos y cuadrados en
las proporciones reales. La semilla determina también la medida, con lo cual
las mediciones anteriores al cambio de reglas —hechas todas en 15x15— no son
comparables con las nuevas.

```bash
python -m training.arena tactical greedy --games 200
```

Estrategias disponibles: `tactical` (la que juega en vivo), `greedy`, `trap`,
`lookahead` y `camper`, que se para a dos celdas del dígito comestible y no lo
come —el hábito del rival de los logs de septiembre, ver
[algoritmo.md](algoritmo.md)—. Los lados se alternan partida por medio para
que ninguna se quede con la ventaja de mover primero.

Hubo por un tiempo un puñado más (`blind`, `greedy-closer`, `unbounded`…) para
medir la regla de cierre y el horizonte acotado del multiplicador. v7 se llevó
las dos cosas que medían, así que se fueron con ellas — ver
[Lo que v7 se llevó](algoritmo.md#lo-que-v7-se-llevó).

Salida:

```
tactical vs greedy:  57.4%  213W-154L-33T  margin    +76  food 19.0 vs 18.5  deaths 48/61
```

- **margin** es la diferencia de puntos promedio por partida. Es mucho menos
  ruidosa que el porcentaje de victorias: conviene mirarla cuando dos
  configuraciones están cerca.
- **deaths** son nuestras muertes contra las del rival. Cada una mueve 1500
  puntos, así que este número suele explicar los resultados raros.

### La arena del cubo

[`training/cube_arena.py`](../training/cube_arena.py) es la misma arena con las
reglas de v11. Cada lado recibe sólo sus tres planos, como en el servidor.

```bash
python -m training.cube_arena cube amnesiac --games 20
```

Hay dos clases de rival. Los **controles** dicen si una pieza sirve: `amnesiac`,
`explorer` y `one-stop` son `cube` con un solo cambio, y `flat` es el bot plano
que nunca cambia de nivel. Los de **otro estilo**, en
[`training/cube_rivals.py`](../training/cube_rivals.py), dicen cómo le va contra
alguien que quiere otra cosa:

| Rival | Qué hace |
| --- | --- |
| `hunter` | Persigue la cabeza del otro y no le cede ningún premio |
| `gunner` | Busca la línea de tiro y dispara mucho antes de que convenga |
| `stargazer` | Deja lo que está haciendo por una estrella, e invencible embiste |

Para jugar contra todos, repartiendo las partidas entre varios procesos:

```bash
python -m training.cube_arena cube all --games 20 --jobs 4
```

No hay límite de tiempo de por medio, así que una semilla repite siempre la
misma partida, con uno o con varios procesos.

El punto de partida, en 28 partidas contra cada uno (semilla 20000):

| Rival | Ganadas | Margen por partida |
| --- | --- | --- |
| `hunter` | 17 | +5630 |
| `gunner` | 19 | +13241 |
| `stargazer` | 26 | +22719 |

Con 28 partidas, 17 ganadas no alcanzan para decir que le gana a `hunter`. Los
tres rivales comparten la memoria y los caminos del bot, así que un error que
esté ahí lo tienen todos y estas partidas no lo muestran.

## El arena no era determinista

Antes que cualquier otra cosa sobre cómo medir, esto, porque invalida en parte
todo lo que se midió hasta el 22/10.

**La misma semilla y el mismo código no jugaban la misma partida.** Tres
corridas de la semilla 1001, sin cambiar una línea:

```
{'A': 37124, 'B': 58924}
{'A': 32879, 'B': 59974}
{'A': 61023, 'B': 33481}    <- acá A gana
```

La causa es `Search.best_move`: ahonda mientras el reloj se lo permita, así
que **cuánto piensa depende de lo que esté haciendo la máquina**. Una pasada
que tarda un milisegundo de más cambia la profundidad, la profundidad cambia
la jugada, y a partir de ahí es otra partida. Una "semilla" fijaba el tablero
y la comida, nunca el juego.

Eso agrega una fuente de ruido *encima* del error de muestreo, y explica
bastante de por qué los A/B de las últimas semanas salían cara o cruz entre
semillas.

El arreglo es `--fixed-depth`, que juega la búsqueda base y no mira el reloj:

```bash
python -m training.arena tactical pacifist --games 40 --seed 1000 --fixed-depth
```

Con eso la misma semilla da el mismo resultado, corrida tras corrida. Lo que
cuesta es poco y está medido: en 174 turnos v8 reales la búsqueda llegaba a la
profundidad base en 150 de ellos igual, y subir el presupuesto midió 48,3%
sobre 120 partidas. O sea que es casi el mismo bot, y a diferencia del bot de
verdad hace dos veces lo mismo.

**Usarlo en todo A/B.** En vivo queda apagado: ahí el reloj es una ventaja, no
un problema.

## Medir en pares, no cara a cara

El determinismo abre una forma de medir bastante mejor que el A/B de siempre,
y conviene usarla antes de gastar una tanda de cuarenta partidas.

Un A/B cara a cara —`tactical` contra `pacifist`— contesta "cuál de los dos
gana", y eso mezcla el cambio con todo lo demás: el lado que toca, la semilla,
y el hecho de que en una partida siempre gana alguien. El cambio de v9 midió
55,0% en dos semillas seguidas, márgenes +2487 y +1453, y parecía una señal
chiquita pero consistente.

**No era el disparo.** Con `--fixed-depth`, la misma semilla jugada por el
mismo bot da la misma partida, así que se puede correr *el mismo lado, la misma
semilla, con y sin* la capacidad de disparar y comparar de a pares. Sobre 40
partidas: **se disparó en 7 y el resultado cambió en 0**. El 55% era el marco,
no el cambio.

La diferencia entre las dos mediciones es que la pareada aísla: las partidas
donde el cambio no se activa son idénticas y se cancelan solas, así que todo
el poder estadístico se concentra en las que sí. Cuarenta partidas cara a cara
tienen un error estándar de 8 puntos; cuarenta pareadas contestan exactamente
cuántas dio vuelta.

Receta: correr con `--fixed-depth`, fijar el lado y la semilla, jugar las dos
configuraciones, y contar **en cuántas partidas cambió el ganador y para qué
lado**. Si el cambio no activa nunca, se ve enseguida y no hay que interpretar
un porcentaje.

## Cómo medir sin engañarse

Tres reglas que salieron de equivocarse.

### 1. El piso de ruido es alto

Se verificó enfrentando la estrategia en vivo **contra una copia exacta de sí
misma**: el resultado esperado es 50%, y midió 46,8% en 400 partidas.

Es decir: **±2,5% en 400 partidas es ruido**. Cualquier diferencia por debajo
de ~55% en esa cantidad de partidas no está demostrada. Varias "mejoras" que
parecían reales en 300 partidas se evaporaron al repetirlas con otras semillas.

Para decidir entre dos configuraciones parecidas hacen falta 600 partidas o
más, y conviene mirar el margen antes que el porcentaje.

### 2. El rival de control tiene que estar aislado

Un error que costó una conclusión entera: las variantes experimentales se
armaban parcheando funciones del módulo compartido, y como ambos jugadores
corren en el mismo proceso, **el parche también le llegaba al rival de
control**. Los dos lados jugaban igual y el resultado daba 50% con ruido, lo
que se leyó como "esta capa no aporta nada".

La forma correcta: copiar el código base a un paquete con otro nombre
(`curbot`/`curgame`) para que sea inmune a los parches, y comparar contra eso.

Receta que se usó para el modelo de carrera: copiar `bot/` y `game/` a
`frozenbot/` y `frozengame/` fuera del repositorio, reescribir los imports
(`from game.` → `from frozengame.`, `from bot.` → `from frozenbot.`) y armar
un script que registre `frozenbot.tactics.TacticalStrategy` como rival en
`run_match`. Los parámetros del bot nuevo se pasan por el constructor de
`ThreePlySearch`, o parcheando las constantes de `game.chain`, que la copia
congelada no ve.

Cuando lo que se quiere medir es **una regla nueva y no un parámetro**, hay un
control más barato y más limpio que la copia congelada: el mismo bot con el
término correspondiente en 0. Para el multiplicador de v4 eso es
`Search(pickup_weight=0.0)` — código idéntico, misma profundidad, mismo todo,
pero ciego al pickup. La diferencia que mida es la regla y nada más, sin la
duda de si la copia congelada perdió por eso o por alguna de las otras diez
cosas que cambiaron desde que se congeló.

Ojo con una trampa que no tiene la copia congelada: el control ciego **sigue
cobrando el multiplicador si pisa un `X` de casualidad**, y está bien que así
sea. Lo que no ve es que le conviene buscarlo.

### 2b. Un parámetro de disputa se mide contra alguien que dispute

El corolario de lo anterior, y costó una conclusión entera por segunda vez.
`PICKUP_WEIGHT` se barrió primero contra el control ciego (`pickup_weight=0`)
y midió 1,0 y 2,0 **idénticos**, así que se dio por bueno el 1,0. Contra un
rival que no va por los `X` da lo mismo cuánto valgan: los agarramos igual
porque no hay nadie enfrente. El barrido no medía nada.

Repetido contra `hungry` —una copia de este mismo bot que sólo cambia ese
número— el barrido dio diferencias reales entre pesos, donde el control ciego
daba empate en todo. (El valor no terminó cambiando: ver
[algoritmo.md](algoritmo.md). Lo que cambió es que ahora hay una medición que
puede decir que no.)

La regla: **un parámetro que decide una disputa hay que barrerlo contra un
rival que la dispute.** El control ciego sirve para preguntar "¿entender esta
regla sirve de algo?"; no sirve para preguntar "¿cuánto debería valer?".

### 2c. Una corrida de 100 partidas no es un resultado

Corolario del mismo episodio, y el error más caro de esta sesión. El peso 2,0
midió 60,0% contra 51,0% del 1,0 en 100 partidas, se escribió como hallazgo, y
con dos semillas más quedó en 54,3% contra 53,7%: empate. El error estándar de
una proporción sobre 100 partidas es 5 puntos, así que 51% y 60% están a menos
de dos, que es exactamente donde vive el ruido.

**Antes de escribir un número como resultado, repetirlo con otra semilla.** Si
la segunda semilla no lo reproduce, no era un resultado. Y el margen promedio
se mueve menos que el porcentaje: cuando las dos métricas se contradicen, la
que manda es el margen.

### 2d. Cuántas partidas hacen falta, de verdad

Lo más caro que se aprendió en todo el proyecto, y se aprendió tarde: **casi
todas las mediciones de esta arena estuvieron siempre por debajo de la
potencia necesaria para ver lo que se les preguntaba.**

Para una diferencia entre dos proporciones cerca del 50%, con 95% de confianza
y 80% de potencia:

| Efecto a detectar | Partidas **por brazo** |
| --- | --- |
| 2 puntos | 9.800 |
| 3 puntos | 4.356 |
| 5 puntos | 1.568 |
| 11,4 puntos | 300 |

Dicho al revés: **con 300 partidas por brazo, lo más chico que se puede
distinguir del ruido son 11,4 puntos.** Una mejora real de 5 puntos —que en
este juego sería enorme— sale de una corrida de 300 exactamente igual que una
mejora de cero. Todos los "no movió nada" de este repositorio medidos con 200
o 300 partidas hay que releerlos como **"no se pudo saber"**, que no es lo
mismo.

Se vio en vivo con el escalado de territorio: a 1.200 partidas por brazo daba
+3,6% (IC [-0,4%, +7,6%]) y parecía a punto de ser algo; a 2.400 quedó en
+0,6% (IC [-2,2%, +3,4%]). La primera mitad era la mitad con suerte.

Qué hacer con esto:

- **Calcular la potencia antes de correr el experimento**, no después.
- Reportar siempre el intervalo. Un número sin intervalo no dice si el
  experimento podía haber contestado que no.
- Preferir métricas de baja varianza. Las muertes y las mordidas se resuelven
  con muestras chicas justamente porque no son proporciones cerca de 0,5: el
  cambio en `_death_score` mostró 58 → 12 muertes sobre 300 partidas, y eso sí
  es concluyente, aunque el porcentaje de victorias del mismo experimento no
  lo fuera.
- **Aparear por semilla.** Las dos ramas juegan las mismas semillas, así que
  los márgenes se aparean y la dificultad propia de cada semilla se cancela.
  `scratchpad/pool.py` hace eso y el test t que sale es bastante más fino que
  comparar dos promedios.

### 3. La arena no es el campeonato

Los rivales de la arena son las otras estrategias de este repositorio. Sirven
como control, pero no son los bots contra los que se juega de verdad.

Vale la pena saber cuánto se parecen. Reconstruyendo, a partir de los logs, el
tablero que cada rival realmente vio y la jugada que hizo, se puede medir qué
política explica mejor su comportamiento:

| Política candidata | Coincidencia con `Cobra` | Con `rivaltres` |
| --- | --- | --- |
| Al azar entre jugadas seguras | 39,6% | 39,1% |
| Comida más cercana por camino real | 67,2% | 67,8% |
| `GreedyStrategy` | 73,1% | 72,0% |
| `TacticalStrategy` (la nuestra) | **74,7%** | **73,5%** |
| Maximizar espacio | 43,5% | 45,1% |

O sea: los rivales fuertes son bots que corren por comida, parecidos al
nuestro. Eso valida usar la arena como control — pero un 74% de coincidencia
no es una réplica, y una mejora medida en la arena puede no transferirse.

## Analizar los logs

No hay herramienta enlatada para esto: los análisis se hacen con scripts
puntuales que leen `logs/`. Las preguntas que más rindieron:

- **¿Perdemos por puntos o por muerte?** Se distingue mirando
  `remaining_moves` en el último turno: si es mayor a 3, la partida se cortó
  porque alguien murió.
- **¿Cuánta comida comió cada uno?** Los saltos del marcador. Desde v4 hay
  que dividir por el multiplicador del que comió antes de leer el dígito: un
  salto de +1800 puede ser un `9` con x2 o un `6` con x3. `multiplier_1` y
  `multiplier_2` vienen en cada turno, así que no hay que reconstruirlo. Un
  salto de exactamente +50 es un pickup, no comida, y **no** hizo crecer a
  nadie.
- **¿Contra quién perdemos?** Agrupar por rival antes de sacar conclusiones
  generales. En un campeonato de 142 partidas, dos rivales concentraban 59 de
  las 63 derrotas; contra el resto el récord era 33-4-2. Promediar todo junto
  escondía eso por completo.
- **¿Por qué perdemos la carrera por comida?** Comparar, turno a turno, la
  distancia propia a la comida más cercana contra la del rival. En las
  partidas perdidas terminamos sistemáticamente más lejos (6,0 pasos contra
  5,4) aun teniendo una porción de territorio parecida.
- **¿Se podía evitar esa muerte?** Rebobinar hasta el último turno con más de
  una jugada legal y comparar las opciones. Ahí se ve si fue un error o si ya
  estaba perdida varios turnos antes.

## Reproducir una partida

```bash
source replay.sh
```

Abre un selector de logs y reproduce la partida en una ventana. Sirve para
mirar una muerte concreta en vez de leer coordenadas.
