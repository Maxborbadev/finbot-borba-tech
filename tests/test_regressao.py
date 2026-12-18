import os
from contextlib import closing
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


class FinbotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            "FINBOT_DB_PATH": str(Path(cls.temp.name) / "test.db"),
            "SECRET_KEY": "test-secret-only",
            "ADMIN_PASSWORD": "test-admin-password",
            "ENV": "test",
            "FINBOT_BOT_TOKEN": "test-bot-token",
        })
        cls.env.start()
        import app as bot
        from admin_painel.app import app as panel
        from db.database import get_connection
        from werkzeug.security import generate_password_hash
        cls.bot, cls.panel, cls.db = bot, panel, staticmethod(get_connection)
        panel.config["TESTING"] = True
        bot.app.config["TESTING"] = True
        with closing(get_connection()) as db, db:
            db.execute(
                "INSERT INTO usuarios (uuid, whatsapp_id, email, senha, estado, plano) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("test-user", "123456", "user@example.com", generate_password_hash("password"), "ativo", "BASIC"),
            )

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        with closing(self.db()) as db, db:
            db.execute("UPDATE usuarios SET status='ativo', conta_ativa=1, plano='BASIC', plano_expira_em=NULL WHERE uuid='test-user'")
            db.execute("DELETE FROM pagamentos WHERE usuario_uuid='test-user'")
        self.client = self.panel.test_client()

    def login_usuario(self):
        with self.client.session_transaction() as sessao:
            sessao["usuario_uuid"] = "test-user"

    def test_api_rejeita_payload_e_token_invalidos(self):
        client = self.bot.app.test_client()
        self.assertEqual(client.post("/mensagem", json={}).status_code, 401)
        headers = {"X-Finbot-Token": "test-bot-token"}
        self.assertEqual(client.post("/mensagem", json=[], headers=headers).status_code, 400)
        self.assertEqual(client.post("/mensagem", json={"telefone": 1}, headers=headers).status_code, 400)

    def test_bloqueio_invalida_sessao_e_bot(self):
        from services.bot_service import processar_mensagem
        self.login_usuario()
        with closing(self.db()) as db, db:
            db.execute("UPDATE usuarios SET status='bloqueado' WHERE uuid='test-user'")
        self.assertEqual(self.client.get("/usuario_painel").status_code, 302)
        self.assertIn("bloqueada", processar_mensagem("123456", "/saldo"))

    def test_plano_basic_preservado_e_expiracao(self):
        from services.permissoes import sincronizar_plano
        sincronizar_plano("test-user")
        with closing(self.db()) as db, db:
            self.assertEqual(db.execute("SELECT plano FROM usuarios WHERE uuid='test-user'").fetchone()[0], "BASIC")
            db.execute("UPDATE usuarios SET plano_expira_em=? WHERE uuid='test-user'", ((datetime.now()-timedelta(days=1)).isoformat(),))
        sincronizar_plano("test-user")
        with closing(self.db()) as db, db:
            self.assertEqual(db.execute("SELECT plano FROM usuarios WHERE uuid='test-user'").fetchone()[0], "FREE")

    def test_pagamento_idempotente_e_vinculado(self):
        from services.pagamentos_service import processar_pagamento
        with closing(self.db()) as db, db:
            db.execute("INSERT INTO pagamentos (usuario_uuid, payment_id) VALUES ('test-user', '123')")
        dados = {"id": 123, "status": "approved", "currency_id": "BRL",
                 "transaction_amount": 6.99, "external_reference": "test-user"}
        with patch("services.pagamentos_service.verificar_pagamento", return_value=dados), patch("services.pagamentos_service.enviar_whatsapp"):
            self.assertTrue(processar_pagamento(123))
            with closing(self.db()) as db, db:
                expira = db.execute("SELECT plano_expira_em FROM usuarios WHERE uuid='test-user'").fetchone()[0]
            self.assertFalse(processar_pagamento(123))
            with closing(self.db()) as db, db:
                self.assertEqual(expira, db.execute("SELECT plano_expira_em FROM usuarios WHERE uuid='test-user'").fetchone()[0])
        dados["external_reference"] = "outro"
        with patch("services.pagamentos_service.verificar_pagamento", return_value=dados):
            self.assertFalse(processar_pagamento(123))

    def test_pagamento_respeita_preco_registrado(self):
        from services.pagamentos_service import processar_pagamento
        with closing(self.db()) as db, db:
            db.execute("INSERT INTO pagamentos (usuario_uuid, payment_id, plano, valor) "
                       "VALUES ('test-user', '456', 'BASIC', 9.90)")
        dados = {"id": 456, "status": "approved", "currency_id": "BRL",
                 "transaction_amount": 6.99, "external_reference": "test-user"}
        with patch("services.pagamentos_service.verificar_pagamento", return_value=dados), patch("services.pagamentos_service.enviar_whatsapp"):
            self.assertFalse(processar_pagamento(456))
            dados["transaction_amount"] = 9.90
            self.assertTrue(processar_pagamento(456))

    def test_parcelas_preservam_total_e_contagem(self):
        from services.cartao import registrar_gasto_cartao
        from services.lancamentos import contar_lancamentos_mes
        with closing(self.db()) as db, db:
            db.execute("INSERT INTO cartoes (usuario_uuid, nome, dia_fechamento, dia_vencimento) "
                       "VALUES ('test-user', 'Teste', 10, 20)")
        try:
            registrar_gasto_cartao("test-user", 100, "Compra", 3)
            with closing(self.db()) as db:
                total = db.execute("SELECT SUM(valor_parcela) FROM gastos_cartao WHERE usuario_uuid='test-user'").fetchone()[0]
            self.assertAlmostEqual(total, 100)
            self.assertEqual(contar_lancamentos_mes("test-user"), 1)
        finally:
            with closing(self.db()) as db, db:
                db.execute("DELETE FROM cartoes WHERE usuario_uuid='test-user'")

    def test_csrf_e_metodos(self):
        self.login_usuario()
        self.assertEqual(self.client.get("/gasto/apagar/1").status_code, 405)
        self.assertEqual(self.client.post("/gasto/apagar/1").status_code, 400)
        self.assertEqual(self.client.get("/admin/usuarios").status_code, 302)
        self.login_usuario()
        self.assertEqual(self.client.get("/categorias").status_code, 200)

    def test_login_e_acao_protegida(self):
        pagina = self.client.get("/")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', pagina.data).group(1).decode()
        resposta = self.client.post("/", data={
            "email": "USER@example.com", "senha": "password", "csrf_token": token,
        })
        self.assertEqual(resposta.status_code, 302)
        pagina = self.client.get("/categorias")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', pagina.data).group(1).decode()
        resposta = self.client.post("/categoria/criar", data={"nome": "Teste", "csrf_token": token})
        self.assertEqual(resposta.status_code, 302)
        with closing(self.db()) as db, db:
            self.assertIsNotNone(db.execute(
                "SELECT 1 FROM categorias WHERE usuario_uuid='test-user' AND nome='Teste'"
            ).fetchone())
            db.execute("DELETE FROM categorias WHERE usuario_uuid='test-user' AND nome='Teste'")

    def test_cartao_exige_plano(self):
        self.login_usuario()
        with closing(self.db()) as db, db:
            db.execute("UPDATE usuarios SET plano='FREE' WHERE uuid='test-user'")
        self.assertEqual(self.client.get("/cartoes").status_code, 403)

    def test_limpeza_admin_ajusta_saldo(self):
        with closing(self.db()) as db, db:
            db.execute("UPDATE usuarios SET saldo=110 WHERE uuid='test-user'")
            db.execute("INSERT INTO compras (usuario_uuid, valor, data) VALUES ('test-user', 10, '2026-01-01')")
            db.execute("INSERT INTO rendas (usuario_uuid, valor, data) VALUES ('test-user', 20, '2026-01-01')")
        with self.client.session_transaction() as sessao:
            sessao["admin_uuid"] = "admin-001"
        pagina = self.client.get("/painel")
        token = re.search(rb'name="csrf-token" content="([^"]+)"', pagina.data).group(1).decode()
        for rota in ("/apagar_gastos/test-user", "/apagar_rendas/test-user"):
            self.assertEqual(self.client.post(rota, data={"csrf_token": token}).status_code, 302)
        with closing(self.db()) as db, db:
            self.assertEqual(db.execute("SELECT saldo FROM usuarios WHERE uuid='test-user'").fetchone()[0], 100)

    def test_paginas_renderizam(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/esqueci-senha").status_code, 200)
        self.login_usuario()
        for url in ("/usuario_painel", "/cartoes", "/resumo", "/categorias"):
            with self.subTest(url=url):
                pagina = self.client.get(url)
                self.assertEqual(pagina.status_code, 200)
                self.assertIn(b"/static/app.css", pagina.data)
                self.assertIn(b"/static/app.js", pagina.data)
        with self.client.session_transaction() as sessao:
            sessao.clear()
            sessao["admin_uuid"] = "admin-001"
        for url in ("/painel", "/admin/usuarios", "/planos", "/admin/aviso", "/admin/usuario/test-user"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_formularios_de_lancamentos(self):
        agora = (datetime.now() - timedelta(minutes=1)).isoformat()
        with closing(self.db()) as db, db:
            gasto = db.execute("INSERT INTO compras (usuario_uuid, descricao, categoria, valor, data) "
                               "VALUES ('test-user', 'Mercado', 'Alimentação', 10, ?)", (agora,)).lastrowid
            renda = db.execute("INSERT INTO rendas (usuario_uuid, descricao, valor, data) "
                               "VALUES ('test-user', 'Salário', 20, ?)", (agora,)).lastrowid
        try:
            self.login_usuario()
            pagina = self.client.get("/usuario_painel")
            self.assertEqual(pagina.status_code, 200)
            for caminho in (f"/gasto/editar/{gasto}", f"/renda/editar/{renda}",
                            f"/gasto/apagar/{gasto}", f"/renda/apagar/{renda}"):
                self.assertIn(caminho.encode(), pagina.data)
        finally:
            with closing(self.db()) as db, db:
                db.execute("DELETE FROM compras WHERE id=?", (gasto,))
                db.execute("DELETE FROM rendas WHERE id=?", (renda,))

    def test_valores_e_vencimentos(self):
        from utils.formatters import parse_valor
        from services.lancamentos import detectar_valor
        from scheduler import proximo_vencimento
        for texto, valor in (("2500", 2500), ("2.500,50", 2500.5), ("4.50", 4.5), ("4.000", 4000)):
            self.assertEqual(parse_valor(texto), valor)
            self.assertEqual(detectar_valor("gastei " + texto + " mercado"), valor)
        for texto in ("NaN", "inf", "-5", "1,234"):
            with self.assertRaises(ValueError):
                parse_valor(texto)
        self.assertEqual(proximo_vencimento(date(2026, 2, 20), 31), date(2026, 2, 28))
        self.assertEqual(proximo_vencimento(date(2026, 12, 31), 5), date(2027, 1, 5))


if __name__ == "__main__":
    unittest.main()
