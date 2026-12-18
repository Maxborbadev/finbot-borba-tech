from contextlib import closing
from decimal import Decimal

from db.database import get_connection


def obter_preco_plano(plano):
    if plano not in ("BASIC", "PREMIUM"):
        raise ValueError("Plano inválido")
    with closing(get_connection()) as db:
        registro = db.execute("SELECT preco FROM planos WHERE nome = ?", (plano,)).fetchone()
    if not registro or registro["preco"] is None:
        raise ValueError("Preço não configurado")
    preco = Decimal(str(registro["preco"]))
    if not preco.is_finite() or preco <= 0 or preco != preco.quantize(Decimal("0.01")):
        raise ValueError("Preço inválido")
    return preco
