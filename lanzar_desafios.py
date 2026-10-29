import os
import time
import random
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()  # lee el archivo .env y carga las variables de entorno

# ======================= CONFIG =======================

BASE_URL = "https://codechallenge.net.ar"
CHALLENGE_URL = f"{BASE_URL}/challenge"

# Se lee desde el archivo .env (variable SESSION_ID). No se hardcodea acá.
SESSION_ID = os.getenv("SESSION_ID")

# Nombre EXACTO de tu bot (tal como aparece en el dropdown "MyBots").
MY_BOT_NAME = os.getenv("MY_BOT_NAME")

# Nombre EXACTO del bot rival (tal como aparece en el dropdown "Online Bots").
TARGET_BOT_NAME = os.getenv("TARGET_BOT_NAME")

# Juego: "snake", o el value que corresponda en el dropdown "Game".
GAME = "snake"

# Cuántos challenges querés crear.
NUM_CHALLENGES = 10
# Rango de espera aleatoria entre cada challenge (en segundos).
# Un delay variable (jitter) es más gentil con el servidor que uno fijo.
MIN_DELAY = 1.3
MAX_DELAY = 1.6

# Códigos que el servidor devuelve cuando aceptó el challenge.
OK_STATUSES = (200, 302)

# ========================================================


def build_bot_map(soup, select_name):
    """Devuelve un dict {nombre_visible: value} para un <select> dado."""
    select = soup.find("select", {"name": select_name})
    if not select:
        raise RuntimeError(f"No encontré el select '{select_name}' en la página.")
    return {
        opt.text.strip(): opt.get("value")
        for opt in select.find_all("option")
        if opt.get("value") is not None
    }


def get_page_context(session):
    """Trae la página /challenge y extrae el csrf token y los mapas de bots."""
    resp = session.get(CHALLENGE_URL)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
    if not csrf_input:
        raise RuntimeError(
            "No encontré csrfmiddlewaretoken en la página. "
            "¿La cookie sessionid es válida?"
        )
    csrf_token = csrf_input.get("value")

    bot1_map = build_bot_map(soup, "bot1")
    bot2_map = build_bot_map(soup, "bot2")

    return csrf_token, bot1_map, bot2_map


def open_session():
    """Sesión de requests con la cookie sessionid ya puesta."""
    if not SESSION_ID:
        raise RuntimeError(
            "No encontré SESSION_ID. Creá un archivo .env al lado de este "
            "script con la línea: SESSION_ID=tu_valor_de_cookie"
        )
    session = requests.Session()
    session.cookies.set("sessionid", SESSION_ID, domain="codechallenge.net.ar")
    return session


def resolve_bot(bot_map, name, dropdown):
    """El value del <option> llamado `name`, o un error que lista las opciones."""
    if name not in bot_map:
        raise RuntimeError(
            f"No encontré '{name}' en {dropdown}. Opciones disponibles: "
            f"{list(bot_map.keys())}"
        )
    return bot_map[name]


def send_challenge(session, csrf_token, bot1_value, bot2_value):
    """Crea un challenge y devuelve (status, location)."""
    data = {
        "csrfmiddlewaretoken": csrf_token,
        "bot1": bot1_value,
        "bot2": bot2_value,
        "game": GAME,
    }
    resp = session.post(
        CHALLENGE_URL, data=data, headers={"Referer": CHALLENGE_URL}, allow_redirects=False
    )
    return resp.status_code, resp.headers.get("Location", "")


def run_challenges(session, csrf_token, bot1_value, bot2_value):
    """Crea NUM_CHALLENGES challenges, cortando ante una respuesta inesperada."""
    for i in range(1, NUM_CHALLENGES + 1):
        status, location = send_challenge(session, csrf_token, bot1_value, bot2_value)
        print(f"[{i}/{NUM_CHALLENGES}] status={status} location={location}")

        if status not in OK_STATUSES:
            print("  -> Respuesta inesperada, deteniendo. Revisá la sessionid/CSRF.")
            return

        time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))


def main():
    if not MY_BOT_NAME or not TARGET_BOT_NAME:
        raise RuntimeError("Definí MY_BOT_NAME y TARGET_BOT_NAME en el archivo .env")
    session = open_session()
    csrf_token, bot1_map, bot2_map = get_page_context(session)

    bot1_value = resolve_bot(bot1_map, MY_BOT_NAME, "MyBots")
    bot2_value = resolve_bot(bot2_map, TARGET_BOT_NAME, "Online Bots")

    print(f"MyBot '{MY_BOT_NAME}' -> value {bot1_value}")
    print(f"Target '{TARGET_BOT_NAME}' -> value {bot2_value}")
    print(f"Creando {NUM_CHALLENGES} challenges...")

    run_challenges(session, csrf_token, bot1_value, bot2_value)

    print("Listo.")


if __name__ == "__main__":
    main()
