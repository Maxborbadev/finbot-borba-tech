from datetime import datetime

from db.database import get_connection
from models.usuario import buscar_usuario_por_uuid


def obter_plano_dados(usuario_uuid):
    usuario = buscar_usuario_por_uuid(usuario_uuid)
    if not usuario:
        return None
    plano = (usuario["plano"] or "FREE").upper()
    if usuario["plano_expira_em"] and datetime.now() > datetime.fromisoformat(usuario["plano_expira_em"]):
        plano = "FREE"
    conn = get_connection()
    try:
        return conn.execute("SELECT * FROM planos WHERE nome = ?", (plano,)).fetchone()
    finally:
        conn.close()


def usuario_premium(plano):
    return (plano or "").upper() == "PREMIUM"


def _tem_permissao(usuario_uuid, permissao):
    plano = obter_plano_dados(usuario_uuid)
    return bool(plano and plano[permissao] == 1)


def pode_usar_cartao(usuario_uuid):
    return _tem_permissao(usuario_uuid, "pode_cartao")


def pode_usar_conta_fixa(usuario_uuid):
    return _tem_permissao(usuario_uuid, "pode_conta_fixa")


def pode_usar_grafico(usuario_uuid):
    return _tem_permissao(usuario_uuid, "pode_grafico")


def sincronizar_plano(usuario_uuid):
    usuario = buscar_usuario_por_uuid(usuario_uuid)
    if not usuario or not usuario["plano_expira_em"]:
        return
    if datetime.now() <= datetime.fromisoformat(usuario["plano_expira_em"]):
        return
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE usuarios SET plano = 'FREE', plano_expira_em = NULL, "
            "origem_premium = NULL WHERE uuid = ?", (usuario_uuid,),
        )
        conn.commit()
    finally:
        conn.close()
