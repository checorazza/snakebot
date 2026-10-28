<div align=center>
<div id="user-content-toc">
  <ul align="center" style="list-style: none;">
    <summary>
      <h1>Snake Bot Challenge</h1>
    </summary>
      Bot para jugar Snake.
  </ul>
</div>

</div>

<div align=center>

</div>

El algoritmo está diseñado alrededor de una idea fundamental:

Una buena jugada de Snake no consiste simplemente en acercarse a la comida; consiste en elegir el movimiento que maximiza las posibilidades de supervivencia y, cuando existe una oportunidad favorable, convertir esa posición en ventaja.

El bot analiza cada turno y puede adoptar distintos comportamientos según el estado de la partida.

# Documentación

La carpeta [`docs/`](docs/) explica el proyecto por dentro:

- [Reglas del juego y protocolo](docs/reglas-del-juego.md)
- [Arquitectura](docs/arquitectura.md)
- [El algoritmo](docs/algoritmo.md)
- [Entrenamiento y medición](docs/entrenamiento.md)
- [Desarrollo](docs/desarrollo.md)

# Ejecución

1. Clone este repositorio `git clone https://github.com/checorazza/snakebot`
2. Cree un archivo `.env` siguiendo el formato de `.env-example`
3. Abra la terminal en el directorio del código y ejecute `source start.sh`

# Características principales

Entre sus principales funcionalidades se encuentran:

- Modelo de choque: desde v7 chocar no termina la partida, cuesta el puntaje
  la primera vez y le regala la cola al rival. Se evita por lo que cuesta, no
  porque mate.
- Estrellas: 50 turnos en los que nada cuesta puntos, y en los que embestir al
  rival lo corta gratis. Se reparten empatadas, así que son una carrera.
- Bombas de proximidad: desde v8 hay zonas que vacían el puntaje sin tocarlas.
  Como nunca hay comida adentro, el bot las rodea en vez de negociarlas.
- Inteligencia de juego
- Detección de movimientos inmediatamente mortales.
- Detección de espacios reducidos.
- Detección de trampas.
- Cálculo de territorio alcanzable.
- Búsqueda de caminos mínimos.
- Competencia por comida: la carrera por la ventana de cinco dígitos se
  simula completa, y el bot corre por el dígito que puede ganar.
- Predicción aproximada de supervivencia.
- Ataque basado en reducción del espacio del oponente.
- Estrategia territorial.
- Simulación de múltiples futuros.

<img src='https://media.tenor.com/XZikH8IpZyIAAAAi/alendadoheroi-dumativa.gif'>
