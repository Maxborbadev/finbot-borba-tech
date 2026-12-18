import os
import mercadopago
import time
import base64
from functools import lru_cache
from uuid import uuid4
from services.planos import obter_preco_plano
from db.database import get_connection
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMP_DIR = os.path.join(BASE_DIR, "whatsapp_bot", "temp")

@lru_cache(maxsize=1)
def obter_sdk():
    token = os.getenv("MP_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("MP_ACCESS_TOKEN não definido no ambiente")
    return mercadopago.SDK(token)


def salvar_qr(qr_base64, nome_arquivo):

    os.makedirs(TEMP_DIR, exist_ok=True)

    nome_arquivo = f"{nome_arquivo}_{int(time.time())}.png"

    img = base64.b64decode(qr_base64)

    caminho = os.path.join(TEMP_DIR, nome_arquivo)

    with open(caminho, "wb") as f:
        f.write(img)

    return caminho


def apagar_qr(caminho):

    try:
        if os.path.exists(caminho):
            os.remove(caminho)
    except Exception as e:
        print("Erro ao apagar QR:", e)


def criar_pix(usuario_uuid, email, plano):

    limpar_pagamentos_pendentes(usuario_uuid)
    db = get_connection()

    db.execute(
        """
        UPDATE pagamentos
        SET status = 'expirado'
        WHERE status = 'pendente'
        AND criado_em < datetime('now', '-30 minutes')
    """
    )
    db.commit()

    pendente = db.execute(
        """
        SELECT 1 FROM pagamentos
        WHERE usuario_uuid = ? AND status = 'pendente'
        LIMIT 1
        """,
        (usuario_uuid,),
    ).fetchone()

    db.close()

    if pendente:
        return {
            "erro": "Você já tem um pagamento PIX pendente. Aguarde ou finalize ele."
        }

    limpar_qr_expirados()

    expiration = (datetime.now(timezone.utc) + timedelta(minutes=30)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z"
    )

    if plano not in ("BASIC", "PREMIUM"):
        return {"erro": "Plano inválido"}
    valor = float(obter_preco_plano(plano))

    payment_data = {
        "transaction_amount": valor,
        "description": f"FinBot {plano}",
        "payment_method_id": "pix",
        "external_reference": usuario_uuid,
        "date_of_expiration": expiration,
        "payer": {"email": email},
        "notification_url": os.getenv("MP_WEBHOOK_URL") or (
            os.getenv("BASE_URL", "http://127.0.0.1:5001").rstrip("/") + "/webhook/mercadopago"
        )
    }

    options = mercadopago.config.RequestOptions(custom_headers={"X-Idempotency-Key": str(uuid4())})
    payment = obter_sdk().payment().create(payment_data, options)

    resposta = payment.get("response")

    if not resposta:
        raise Exception("Resposta vazia do Mercado Pago")

    if "point_of_interaction" not in resposta:
        raise Exception(f"Erro ao gerar PIX: {resposta}")

    pix = resposta["point_of_interaction"]["transaction_data"]["qr_code"]
    qr_base64 = resposta["point_of_interaction"]["transaction_data"]["qr_code_base64"]

    payment_id = resposta["id"]

    db = get_connection()

    db.execute(
        """
        INSERT INTO pagamentos (usuario_uuid, payment_id, status, criado_em, plano, valor)
        VALUES (?, ?, 'pendente', datetime('now'), ?, ?)
        """,
        (usuario_uuid, payment_id, plano, valor),
    )

    db.commit()
    db.close()

    return {"pix": pix, "qr_base64": qr_base64, "payment_id": payment_id, "valor": valor}


def limpar_qr_expirados():

    pasta = TEMP_DIR

    if not os.path.exists(pasta):
        return

    agora = time.time()

    for arquivo in os.listdir(pasta):

        caminho = os.path.join(pasta, arquivo)

        if not os.path.isfile(caminho):
            continue

        idade = agora - os.path.getmtime(caminho)

        # 40 minutos (PIX expira em 30)
        if idade > 2400:
            try:
                os.remove(caminho)
                print("QR expirado removido:", arquivo)
            except:
                pass


def verificar_pagamento(payment_id):

    payment = obter_sdk().payment().get(payment_id)
    if payment.get("status") != 200 or not isinstance(payment.get("response"), dict):
        raise RuntimeError("Não foi possível consultar o pagamento")
    return payment["response"]


def limpar_pagamentos_pendentes(usuario_uuid):
    db = get_connection()
    try:
        pagamentos = db.execute(
            "SELECT payment_id FROM pagamentos WHERE usuario_uuid = ? AND status = 'pendente'",
            (usuario_uuid,),
        ).fetchall()
    finally:
        db.close()

    for pagamento in pagamentos:
        payment_id = pagamento["payment_id"]
        status = verificar_pagamento(payment_id).get("status")
        if status == "approved":
            # A ativação e a marcação do pagamento ocorrem na mesma transação.
            from services.pagamentos_service import processar_pagamento
            processar_pagamento(payment_id)
        elif status in ("cancelled", "rejected", "refunded", "charged_back", "expired"):
            db = get_connection()
            try:
                db.execute(
                    "UPDATE pagamentos SET status = ? WHERE payment_id = ? AND status = 'pendente'",
                    ("expirado" if status == "expired" else "cancelado", payment_id),
                )
                db.commit()
            finally:
                db.close()
