import logging
import os

import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)
BOT_URL = os.getenv("BOT_URL", "http://127.0.0.1:3000").rstrip("/")


def _headers():
    token = os.getenv("FINBOT_BOT_TOKEN")
    return {"X-Finbot-Token": token} if token else {}


def enviar_whatsapp(numero, mensagem):
    if not numero or not mensagem:
        return False
    try:
        resposta = requests.post(
            f"{BOT_URL}/enviar", json={"numero": numero, "mensagem": mensagem},
            headers=_headers(), timeout=5,
        )
        resposta.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("Falha ao encaminhar mensagem ao bot")
        return False


def enviar_whatsapp_documento(numero, caminho_pdf):
    if not numero:
        return False
    try:
        with open(caminho_pdf, "rb") as arquivo:
            resposta = requests.post(
                f"{BOT_URL}/enviar-documento", files={"arquivo": arquivo},
                data={"numero": numero}, headers=_headers(), timeout=10,
            )
        resposta.raise_for_status()
        os.remove(caminho_pdf)
        return True
    except (requests.RequestException, OSError):
        logger.exception("Falha ao enviar ou remover o PDF")
        return False
