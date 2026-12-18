"""Inicia o painel com dados fictícios em um SQLite local separado."""
import os
import secrets
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
LOCAL.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "backend"))

# Estas opções ficam restritas ao processo de demonstração.
os.environ.update({
    "ENV": "development",
    "FINBOT_DB_PATH": str(LOCAL / "finbot-demo.db"),
    "SECRET_KEY": secrets.token_hex(32),
    "ADMIN_PASSWORD": "FinBotLocal2026!",
    "BASE_URL": "http://127.0.0.1:5001",
    "BOT_URL": "http://127.0.0.1:1",
    "EMAIL_USER": "",
    "EMAIL_PASSWORD": "",
    "MP_ACCESS_TOKEN": "",
})

from db.database import criar_tabelas, criar_admin_padrao, get_connection
from werkzeug.security import generate_password_hash


def preparar_demo():
    criar_tabelas()
    criar_admin_padrao()
    with closing(get_connection()) as db, db:
        if db.execute("SELECT 1 FROM usuarios WHERE uuid = 'demo-local'").fetchone():
            return
        db.execute(
            "INSERT INTO usuarios (uuid, nome, email, senha, tipo_usuario, estado, plano, saldo) "
            "VALUES (?, ?, ?, ?, 'usuario', 'ativo', 'PREMIUM', ?)",
            ("demo-local", "Marina Costa", "demo@finbot.local",
             generate_password_hash("FinBotDemo2026!"), 3250),
        )
        agora = datetime.now()
        for dias, valor, descricao, categoria in (
            (0, 120, "Mercado", "Alimentação"), (1, 45, "Transporte", "Transporte"),
            (3, 850, "Aluguel", "Moradia"), (5, 135, "Restaurante", "Alimentação"),
        ):
            data = (agora - timedelta(days=min(dias, agora.day - 1))).isoformat(sep=" ")
            db.execute("INSERT INTO compras (usuario_uuid, valor, descricao, categoria, data) "
                       "VALUES ('demo-local', ?, ?, ?, ?)", (valor, descricao, categoria, data))
        db.execute("INSERT INTO rendas (usuario_uuid, valor, descricao, data) "
                   "VALUES ('demo-local', 5200, 'Salário', ?)",
                   (agora.replace(day=1).isoformat(sep=" "),))
        db.execute("INSERT INTO cartoes (usuario_uuid, nome, dia_fechamento, dia_vencimento) "
                   "VALUES ('demo-local', 'Cartão principal', 25, 5)")


if __name__ == "__main__":
    preparar_demo()
    from admin_painel.app import app

    print("Painel local: http://127.0.0.1:5001")
    print("Admin inicial: admin@finbot.com | FinBotLocal2026!")
    print("Usuário demo inicial: demo@finbot.local | FinBotDemo2026!")
    app.run(host="127.0.0.1", port=5001, debug=False)
