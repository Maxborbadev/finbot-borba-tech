from functools import wraps

from flask import redirect, session, url_for
from db.database import get_connection


def _sessao_valida(chave, tipo):
    identificador = session.get(chave)
    if not identificador:
        return False
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT 1 FROM usuarios WHERE uuid = ? AND tipo_usuario = ? "
            "AND status = 'ativo' AND conta_ativa = 1",
            (identificador, tipo),
        ).fetchone() is not None
    finally:
        conn.close()


def _proteger(tipos):
    def decorar(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not any(_sessao_valida(chave, tipo) for chave, tipo in tipos):
                session.clear()
                return redirect(url_for("auth.login"))
            return func(*args, **kwargs)
        return wrapper
    return decorar


usuario_required = _proteger((("usuario_uuid", "usuario"),))
admin_required = _proteger((("admin_uuid", "admin"),))
login_required = _proteger((("usuario_uuid", "usuario"), ("admin_uuid", "admin")))
