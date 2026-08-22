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

El algoritmo está diseñado alrededor de una idea fundamental:

Una buena jugada de Snake no consiste simplemente en acercarse a la comida; consiste en elegir el movimiento que maximiza las posibilidades de supervivencia y, cuando existe una oportunidad favorable, convertir esa posición en ventaja.

El bot analiza cada turno y puede adoptar distintos comportamientos según el estado de la partida:

- Escapar de situaciones peligrosas.
- Atacar al oponente.
- Jugar agresivamente cuando existe una oportunidad.
- Competir por comida.
- Preservar territorio y movilidad.
- Simular posibles futuros.
- Evaluar movimientos mediante Monte Carlo.
- Registrar partidas para analizar posteriormente el comportamiento.

# Ejecución

1. Clone este repositorio `git clone https://github.com/checorazza/snakebot`
2. Cree un archivo `.env` siguiendo el formato de `.env-example`
3. Abra la terminal en el directorio del código y ejecute `source start.sh`

# Características principales

El proyecto implementa un bot de Snake con una arquitectura modular que separa claramente:

- Comunicación con el servidor.
- Interpretación del estado del juego.
- Representación matemática del tablero.
- Evaluación de seguridad.
- Análisis de la situación.
- Selección de una táctica.
- Selección concreta del movimiento.
- Simulación de futuros posibles.
- Registro de partidas.
- Visualización y reproducción.

Entre sus principales funcionalidades se encuentran:

- Inteligencia de juego
- Detección de movimientos inmediatamente mortales.
- Detección de espacios reducidos.
- Detección de trampas.
- Cálculo de territorio alcanzable.
- Búsqueda de caminos mínimos.
- Competencia por comida.
- Predicción aproximada de supervivencia.
- Ataque basado en reducción del espacio del oponente.
- Estrategia territorial.
- Simulación de múltiples futuros.
- Simulación Monte Carlo.

# Arquitectura general

La arquitectura puede entenderse como cinco grandes capas:

┌─────────────────────────────────────────────┐
│                 SERVIDOR                    │
│              Snake Challenge               │
└──────────────────┬──────────────────────────┘
                   │ WebSocket / JSON
                   ▼
┌─────────────────────────────────────────────┐
│             CLIENTE WEBSOCKET               │
│       conexión / recepción / envío          │
└──────────────────┬──────────────────────────┘
                   │ Eventos
                   ▼
┌─────────────────────────────────────────────┐
│               SNAKE BOT                     │
│       eventos → estado → estrategia         │
└──────────────────┬──────────────────────────┘
                   │ TurnState
                   ▼
┌─────────────────────────────────────────────┐
│           GAME ANALYSIS / TACTICS           │
│ seguridad / territorio / comida / ataque    │
└──────────────────┬──────────────────────────┘
                   │ estrategia seleccionada
                   ▼
┌─────────────────────────────────────────────┐
│          MOVEMENT STRATEGY                  │
│ escape / attack / food / survival / etc.    │
└──────────────────┬──────────────────────────┘
                   │ Direction
                   ▼
              movimiento

<img src='https://media.tenor.com/XZikH8IpZyIAAAAi/alendadoheroi-dumativa.gif'>
