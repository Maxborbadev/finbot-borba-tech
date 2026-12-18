from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from db.database import get_connection
from services.mercado_pago import verificar_pagamento
from services.mensagens import msg_plano_basic_ativado, msg_plano_premium_ativado
from utils.whatsapp import enviar_whatsapp


PLANOS_POR_VALOR = {Decimal("6.99"): "BASIC", Decimal("15.00"): "PREMIUM"}


def processar_pagamento(payment_id):
    pagamento = verificar_pagamento(payment_id)
    if not isinstance(pagamento, dict) or pagamento.get("status") != "approved":
        return False
    if str(pagamento.get("id")) != str(payment_id):
        return False
    if pagamento.get("currency_id", "BRL") != "BRL":
        return False
    try:
        valor = Decimal(str(pagamento.get("transaction_amount")))
    except InvalidOperation:
        return False
    referencia = pagamento.get("external_reference")
    if not valor.is_finite() or not referencia:
        return False

    db = get_connection()
    try:
        # Serializa notificações repetidas para evitar ativação duplicada.
        db.execute("BEGIN IMMEDIATE")
        registro = db.execute(
            "SELECT p.status, p.plano AS plano_pago, p.valor, u.plano, u.plano_expira_em, u.whatsapp_id "
            "FROM pagamentos p JOIN usuarios u ON u.uuid = p.usuario_uuid "
            "WHERE p.payment_id = ? AND p.usuario_uuid = ?",
            (str(payment_id), referencia),
        ).fetchone()
        if not registro or registro["status"] == "aprovado":
            db.rollback()
            return False

        if registro["plano_pago"]:
            plano = registro["plano_pago"]
            if (plano not in ("BASIC", "PREMIUM") or registro["valor"] is None
                    or Decimal(str(registro["valor"])) != valor):
                db.rollback()
                return False
        else:
            # Pagamentos antigos não armazenavam o plano e o preço.
            plano = PLANOS_POR_VALOR.get(valor)
            if not plano:
                db.rollback()
                return False

        agora = datetime.now()
        inicio = agora
        if registro["plano"] == plano and registro["plano_expira_em"]:
            inicio = max(agora, datetime.fromisoformat(registro["plano_expira_em"]))
        expira = inicio + timedelta(days=30)
        db.execute(
            "UPDATE pagamentos SET status = 'aprovado', valor = ? WHERE payment_id = ?",
            (float(valor), str(payment_id)),
        )
        db.execute(
            "UPDATE usuarios SET plano = ?, plano_expira_em = ?, origem_premium = 'pago' "
            "WHERE uuid = ?",
            (plano, expira.isoformat(sep=" "), referencia),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    if registro["whatsapp_id"]:
        mensagem = (msg_plano_basic_ativado(expira) if plano == "BASIC"
                    else msg_plano_premium_ativado(expira))
        enviar_whatsapp(registro["whatsapp_id"], mensagem)
    return True
