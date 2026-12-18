import math
import re


def parse_valor(texto):
    if not isinstance(texto, str):
        raise ValueError("Valor inválido")
    texto = texto.strip().replace(" ", "")
    if not re.fullmatch(r"(?:\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[,.]\d{1,2})?)", texto):
        raise ValueError("Valor inválido")
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", texto):
        texto = texto.replace(".", "")
    valor = float(texto)
    if not math.isfinite(valor):
        raise ValueError("Valor inválido")
    return valor


def dinheiro(valor):
    if valor is None:
        return "0,00"
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
