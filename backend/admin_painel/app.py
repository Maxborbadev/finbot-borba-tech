import os

from flask import Flask, request

from config import Config
from admin_painel.extensions import csrf
from admin_painel.decorators import login_required
from admin_painel.routes.cartao_routes import cartao_bp
from admin_painel.routes.gastos_routes import gastos_bp
from admin_painel.routes.admin_routes import admin_bp
from admin_painel.routes.usuario_routes import usuario_bp
from admin_painel.routes.auth_routes import auth_bp
from services.admin_service import grafico_mes_usuario, grafico_pizza_gastos
from services.pagamentos_service import processar_pagamento
from utils.formatters import dinheiro
from db.database import fechar_conexoes
from flask import session

app = Flask(__name__)
app.teardown_appcontext(fechar_conexoes)
if not Config.SECRET_KEY:
    raise RuntimeError("Defina SECRET_KEY no ambiente para iniciar o painel.")
app.config.update(
    SECRET_KEY=Config.SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("ENV") == "production",
    MAX_CONTENT_LENGTH=1024 * 1024,
)
csrf.init_app(app)

for blueprint in (cartao_bp, gastos_bp, admin_bp, usuario_bp, auth_bp):
    app.register_blueprint(blueprint)
app.jinja_env.filters["dinheiro"] = dinheiro


@app.context_processor
def contexto_navegacao():
    usuario_uuid = session.get("usuario_uuid")
    if not usuario_uuid:
        return {}
    from models.usuario import buscar_usuario_por_uuid
    from services.permissoes import pode_usar_cartao
    return {"usuario": buscar_usuario_por_uuid(usuario_uuid),
            "can_cards": pode_usar_cartao(usuario_uuid)}


@app.get("/grafico/usuario")
@login_required
def grafico_usuario():
    usuario_uuid = session.get("usuario_uuid") or request.args.get("usuario")
    return grafico_mes_usuario(usuario_uuid)


@app.get("/grafico/pizza")
@login_required
def grafico_pizza():
    usuario_uuid = session.get("usuario_uuid") or request.args.get("usuario")
    return grafico_pizza_gastos(usuario_uuid)


@app.post("/webhook/mercadopago")
@csrf.exempt
def webhook_mercadopago():
    data = request.get_json(silent=True)
    if isinstance(data, dict) and data.get("type") == "payment":
        detalhes = data.get("data")
        if isinstance(detalhes, dict) and detalhes.get("id"):
            processar_pagamento(detalhes["id"])
    return "ok"


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
