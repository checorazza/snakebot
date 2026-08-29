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
NUM_CHALLENGES = 50
 
# Rango de espera aleatoria entre cada challenge (en segundos).
# Un delay variable (jitter) es más gentil con el servidor que uno fijo.
MIN_DELAY = 0.3
MAX_DELAY = 0.6
 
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
 
 
def main():
    if not SESSION_ID:
        raise RuntimeError(
            "No encontré SESSION_ID. Creá un archivo .env al lado de este "
            "script con la línea: SESSION_ID=tu_valor_de_cookie"
        )
 
    session = requests.Session()
    session.cookies.set("sessionid", SESSION_ID, domain="codechallenge.net.ar")
 
    csrf_token, bot1_map, bot2_map = get_page_context(session)
 
    if MY_BOT_NAME not in bot1_map:
        raise RuntimeError(
            f"No encontré '{MY_BOT_NAME}' en MyBots. Opciones disponibles: "
            f"{list(bot1_map.keys())}"
        )
    if TARGET_BOT_NAME not in bot2_map:
        raise RuntimeError(
            f"No encontré '{TARGET_BOT_NAME}' en Online Bots. Opciones disponibles: "
            f"{list(bot2_map.keys())}"
        )
 
    bot1_value = bot1_map[MY_BOT_NAME]
    bot2_value = bot2_map[TARGET_BOT_NAME]
 
    print(f"MyBot '{MY_BOT_NAME}' -> value {bot1_value}")
    print(f"Target '{TARGET_BOT_NAME}' -> value {bot2_value}")
    print(f"Creando {NUM_CHALLENGES} challenges...")
 
    headers = {
        "Referer": CHALLENGE_URL,
    }
 
    for i in range(1, NUM_CHALLENGES + 1):
        data = {
            "csrfmiddlewaretoken": csrf_token,
            "bot1": bot1_value,
            "bot2": bot2_value,
            "game": GAME,
        }
        resp = session.post(
            CHALLENGE_URL, data=data, headers=headers, allow_redirects=False
        )
 
        status = resp.status_code
        location = resp.headers.get("Location", "")
        print(f"[{i}/{NUM_CHALLENGES}] status={status} location={location}")
 
        if status not in (200, 302):
            print("  -> Respuesta inesperada, deteniendo. Revisá la sessionid/CSRF.")
            break
 
        delay = random.uniform(MIN_DELAY, MAX_DELAY)
        time.sleep(delay)
 
    print("Listo.")
 
 
if __name__ == "__main__":
    main()
 