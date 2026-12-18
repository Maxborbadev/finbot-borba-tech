import os
import hmac
from dotenv import load_dotenv

load_dotenv()
ENV = os.getenv("ENV")
if ENV == "production" and not os.getenv("FINBOT_BOT_TOKEN"):
    raise RuntimeError("Defina FINBOT_BOT_TOKEN em produção.")
print("Ambiente:", ENV)

from flask import Flask, request, jsonify
from werkzeug.exceptions import HTTPException
from services.bot_service import processar_mensagem
from db.database import criar_tabelas, criar_admin_padrao, fechar_conexoes
from utils.formatters import dinheiro 


app = Flask(__name__)
app.teardown_appcontext(fechar_conexoes)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

app.jinja_env.filters["dinheiro"] = dinheiro


# ─────────────────────────
# INICIALIZA O BANCO (1x)
# ─────────────────────────
criar_tabelas()
criar_admin_padrao()


# ─────────────────────────
# ENDPOINT DO BOT
# ─────────────────────────
@app.route("/mensagem", methods=["POST"])
def receber_mensagem():
    try:
        token = os.getenv("FINBOT_BOT_TOKEN")
        if token and not hmac.compare_digest(
            request.headers.get("X-Finbot-Token", "").encode(), token.encode()
        ):
            return jsonify({"resposta": "Não autorizado."}), 401
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"resposta": "JSON inválido."}), 400
        if not isinstance(data.get("telefone"), str) or not isinstance(data.get("texto"), str):
            return jsonify({"resposta": "Telefone e texto são obrigatórios."}), 400

        whatsapp_id = str(data.get("telefone", "")).strip()
        texto = str(data.get("texto", "")).strip()

        if not whatsapp_id or not texto:
            return jsonify({"resposta": ""})

        resposta = processar_mensagem(whatsapp_id, texto)
        return jsonify({"resposta": resposta})

    except HTTPException:
        raise
    except Exception:
        app.logger.exception("Falha ao processar mensagem")
        return (
            jsonify(
                {
                    "resposta": "Ocorreu um erro ao processar sua mensagem. Tente novamente."
                }
            ),
            500,
        )


if __name__ == "__main__":

    if ENV == "development":
        app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)

    else:
        app.run(host="127.0.0.1", port=5000)
