import re

from utils.formatters import parse_valor, dinheiro
from services import mensagens
from services.categoria_auto import detectar_categoria
from datetime import datetime
from db.database import get_connection

from models.usuario import buscar_usuario_por_uuid
from models.gasto import registrar_gasto
from models.renda import registrar_renda
from services.mensagens import msg_limite_atingido, msg_aviso_limite
from services.comandos.cartao import processar_cartao


PALAVRAS_GASTO = [
    "gastei",
    "paguei",
    "comprei",
    "gasto",
    "pago",
]

PALAVRAS_RENDA = [
    "recebi",
    "ganhei",
    "ganho",
    "recebido",
]

PADRAO_VALOR = r"(?<![\w.,-])(?:\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[,.]\d{1,2})?)(?![\w.,])"


def contar_lancamentos_mes(usuario_uuid):
    conn = get_connection()
    cursor = conn.cursor()

    agora = datetime.now()
    mes = agora.month
    ano = agora.year

    # Contar gastos (compras)
    cursor.execute(
        """
        SELECT COUNT(*) as total
        FROM compras
        WHERE usuario_uuid = ?
        AND strftime('%m', data) = ?
        AND strftime('%Y', data) = ?
    """,
        (usuario_uuid, f"{mes:02d}", str(ano)),
    )

    total_gastos = cursor.fetchone()["total"]

    # Contar rendas
    cursor.execute(
        """
        SELECT COUNT(*) as total
        FROM rendas
        WHERE usuario_uuid = ?
        AND strftime('%m', data) = ?
        AND strftime('%Y', data) = ?
    """,
        (usuario_uuid, f"{mes:02d}", str(ano)),
    )

    total_rendas = cursor.fetchone()["total"]

    total_cartoes = conn.execute(
        "SELECT COUNT(DISTINCT COALESCE(compra_id, 'id-' || id)) FROM gastos_cartao "
        "WHERE usuario_uuid = ? AND strftime('%m', data_compra) = ? "
        "AND strftime('%Y', data_compra) = ?",
        (usuario_uuid, f"{mes:02d}", str(ano)),
    ).fetchone()[0]
    conn.close()
    return total_gastos + total_rendas + total_cartoes


def detectar_valor(texto):

    numeros = re.findall(PADRAO_VALOR, texto)

    if not numeros:
        return None

    try:
        return parse_valor(numeros[0])
    except Exception:
        return None


def detectar_intencao(texto):

    for palavra in PALAVRAS_RENDA:
        if palavra in texto:
            return "renda"

    for palavra in PALAVRAS_GASTO:
        if palavra in texto:
            return "gasto"

    return None


def extrair_descricao(texto_original):

    descricao = re.sub(
        PADRAO_VALOR, "", texto_original, count=1
    )

    descricao = re.sub(
        r"^(cartao|cartão|gastei|paguei|comprei|pix|recebi|ganhei)\s*",
        "",
        descricao,
        flags=re.IGNORECASE,
    )

    return descricao.strip()


def processar_lancamento(
    usuario_uuid, mensagem, mensagem_original, buscar_cartao_ativo
):
    # =========================
    # CONTROLE DE LIMITE POR PLANO
    # =========================
    from services.permissoes import obter_plano_dados

    plano_dados = obter_plano_dados(usuario_uuid)

    # Segurança: se não achar plano
    if not plano_dados:
        limite = 10  # fallback FREE
    else:
        limite = plano_dados["limite_mensal"]

    total = contar_lancamentos_mes(usuario_uuid)

    # BLOQUEIO
    if total >= limite:
        return msg_limite_atingido()

    # AVISO (faltando 3)
    restantes = limite - total
    aviso_limite = None

    if restantes == 3:
        aviso_limite = msg_aviso_limite()

    # =========================
    # COMANDO CARTAO
    # =========================
    if mensagem.startswith("cartao") or mensagem.startswith("cartão"):
        from services.permissoes import pode_usar_cartao
        if not pode_usar_cartao(usuario_uuid):
            return mensagens.msg_plano_pago()

        resposta = processar_cartao(
            usuario_uuid, mensagem_original, buscar_cartao_ativo
        )

        if resposta:
            return resposta

    valor = detectar_valor(mensagem)

    if valor is None or valor <= 0:
        return (
            "❌ Não encontrei o valor na sua mensagem.\n\n"
            "Digite o valor junto com a descrição.\n\n"
            "Exemplos:\n"
            "• gastei 35 mercado\n"
            "• recebi 500 freelance\n"
            "• cartão 200 ifood"
        )

    texto_sem_numero = re.sub(
        PADRAO_VALOR, "", mensagem_original, count=1
    ).strip()

    if texto_sem_numero == "":
        return (
            "Você enviou apenas um valor.\n\n"
            "Diga o que aconteceu com esse valor.\n\n"
            "Exemplos:\n"
            "• gastei 50 mercado\n"
            "• recebi 120 freelance\n"
            "• cartão 30 lanche"
        )

    descricao = extrair_descricao(mensagem_original)

    # =========================
    # RENDA
    # =========================
    intencao = detectar_intencao(mensagem)

    if not intencao:
        intencao = "gasto"

    # =========================
    # RENDA
    # =========================
    if intencao == "renda":

        registrar_renda(usuario_uuid, valor, descricao)

        usuario_atualizado = buscar_usuario_por_uuid(usuario_uuid)

        saldo_atual = usuario_atualizado["saldo"]

        resposta = mensagens.msg_renda_registrada(
            descricao, dinheiro(valor), dinheiro(saldo_atual)
        )

        if aviso_limite:
            resposta += "\n\n" + aviso_limite

        return resposta

    # =========================
    # GASTO
    # =========================
    if intencao == "gasto":

        categoria = detectar_categoria(mensagem_original)

        registrar_gasto(usuario_uuid, valor, descricao, categoria)

        usuario_atualizado = buscar_usuario_por_uuid(usuario_uuid)

        saldo_atual = usuario_atualizado["saldo"]

        resposta = mensagens.msg_gasto_registrado(
            descricao, categoria, dinheiro(valor), dinheiro(saldo_atual)
        )

        if aviso_limite:
            resposta += "\n\n" + aviso_limite

        return resposta
