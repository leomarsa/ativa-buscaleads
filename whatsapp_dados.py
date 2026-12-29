"""WhatsApp Connect: configuração, instâncias, números autorizados e mensagens enviadas (SQLite).

A integração nasce desativada. Mensagem de teste só vai para número autorizado; mensagem a lead vai uma por vez, depois
da confirmação na tela. Use somente na thread principal.
"""
import cofre
import database
import permissoes
import whatsapp_api as W
from whatsapp_api import ErroEvolution

NOME_STATUS = {"enviando": "Enviando", "enviada": "Enviada", "falha": "Falha"}
AGORA = "datetime('now', 'localtime')"


# ------------------------------------------------------------ configuração
def obter(chave: str) -> str:
    return database.obter_config("whatsapp_" + chave)


def salvar(**valores):
    database.salvar_configs({"whatsapp_" + k: v for k, v in valores.items()})


def ativo() -> bool:
    return obter("ativo") == "1"


def configurado() -> bool:
    return bool(obter("url") and cofre.obter(cofre.EVOLUTION))


def salvar_configuracao(url: str, instancia: str, chave: str = ""):
    """Chave em branco mantém a atual, desde que o servidor seja o mesmo."""
    url, instancia, anterior = W.validar_url(url), W.validar_instancia(instancia), obter("url")
    if not chave and not cofre.obter(cofre.EVOLUTION):
        raise ErroEvolution("Informe a API Key.")
    if not chave and url != anterior:
        raise ErroEvolution("A URL do servidor mudou. Informe a API Key desse servidor.")
    if chave:
        cofre.salvar(cofre.EVOLUTION, chave)
    novos = {"url": url, "instancia": instancia}
    if url != anterior:
        novos.update(servidor="", versao="", estado="")
    elif instancia != obter("instancia"):
        novos["estado"] = ""
    salvar(**novos)


def cliente() -> W.ClienteEvolution:
    chave = cofre.obter(cofre.EVOLUTION)
    if not obter("url") or not chave:
        raise ErroEvolution("Salve a URL e a API Key da Evolution API.")
    return W.ClienteEvolution(obter("url"), chave)


def situacao() -> tuple:
    """(texto, tipo do selo) para o cabeçalho da tela."""
    if not configurado():
        return "Não configurado", "neutro"
    if not ativo():
        return "Desativado", "alerta"
    return ("Conectado", "ok") if obter("estado") == "open" else ("Ativo, sem conexão", "info")


def registrar_estado(nome: str, estado: str):
    if nome == obter("instancia"):
        salvar(estado=estado)
    with database.conexao() as con:
        con.execute(f"UPDATE whatsapp_instancias SET estado = ?, verificada_em = {AGORA} WHERE nome = ?", (estado, nome))


# ------------------------------------------------------------ instâncias (espelho da lista do servidor)
def sincronizar_instancias(lista: list):
    with database.conexao() as con:
        con.execute("DELETE FROM whatsapp_instancias")
        con.executemany("INSERT INTO whatsapp_instancias (nome, integracao, numero, perfil, estado) "
                        "VALUES (:nome, :integracao, :numero, :perfil, :estado)", lista)
    salvar(estado=next((i["estado"] for i in lista if i["nome"] == obter("instancia")), ""))


def instancias() -> list:
    return [dict(r) for r in database.conexao().execute("SELECT * FROM whatsapp_instancias ORDER BY nome")]


# ------------------------------------------------------------ números autorizados
def autorizados() -> list:
    return [dict(r) for r in database.conexao().execute("SELECT * FROM whatsapp_autorizados ORDER BY nome, numero")]


def salvar_autorizado(numero: str, nome: str = "", ativo: bool = True, aid: int = None):
    numero = W.normalizar_numero(numero)
    with database.conexao() as con:
        if con.execute("SELECT 1 FROM whatsapp_autorizados WHERE numero = ? AND id IS NOT ?", (numero, aid)).fetchone():
            raise ErroEvolution("Este número já está cadastrado.")
        if aid:
            con.execute("UPDATE whatsapp_autorizados SET numero = ?, nome = ?, ativo = ? WHERE id = ?",
                        (numero, nome.strip(), int(ativo), aid))
        else:
            con.execute("INSERT INTO whatsapp_autorizados (numero, nome, ativo) VALUES (?, ?, ?)",
                        (numero, nome.strip(), int(ativo)))


def excluir_autorizado(aid: int):
    with database.conexao() as con:
        con.execute("DELETE FROM whatsapp_autorizados WHERE id = ?", (aid,))


# ------------------------------------------------------------ números com WhatsApp
def numero_verificavel(telefone: str) -> str:
    """Número com DDI, ou "" quando não pode ter WhatsApp (vazio, incompleto, 0800)."""
    try:
        numero = W.normalizar_numero(telefone)
    except ErroEvolution:
        return ""
    return "" if numero.startswith("550") else numero


def verificados() -> dict:
    return {r["numero"]: bool(r["existe"]) for r in database.conexao().execute("SELECT numero, existe FROM whatsapp_numeros")}


def salvar_verificados(resultado: dict):
    with database.conexao() as con:
        con.executemany(f"INSERT OR REPLACE INTO whatsapp_numeros (numero, existe, verificado_em) VALUES (?, ?, {AGORA})",
                        [(n, int(e)) for n, e in resultado.items()])


# ------------------------------------------------------------ mensagens
def _conferir(numero: str, lead_id, campanha_id=None, documento=""):
    if not configurado() or not ativo():
        raise ErroEvolution("Configure e ative a integração na tela WhatsApp Connect antes de enviar.")
    con = database.conexao()
    if documento:                           # pedido de venda: o cliente é da casa, mas quem pediu para sair continua fora
        permissoes.conferir(numero)
    elif lead_id is None:
        if not con.execute("SELECT 1 FROM whatsapp_autorizados WHERE numero = ? AND ativo = 1", (numero,)).fetchone():
            raise ErroEvolution("O número não está na lista de autorizados.")
    elif not con.execute("SELECT 1 FROM leads WHERE id = ?", (lead_id,)).fetchone():
        raise ErroEvolution("Este lead foi excluído.")
    else:
        permissoes.conferir(numero, campanha_id is not None)


def registrar_envio(numero: str, texto: str, lead_id: int = None, imagem: str = "", campanha_id: int = None,
                    pedido_id: int = None, documento: str = "") -> dict:
    """Registra antes de enviar, para nunca haver mensagem enviada sem histórico. Campanha exige autorização do número."""
    numero, texto = W.normalizar_numero(numero), texto.strip()
    if not texto:
        raise ErroEvolution("Escreva a mensagem.")
    _conferir(numero, lead_id, campanha_id, documento)
    with database.conexao() as con:
        mid = con.execute("INSERT INTO whatsapp_mensagens (lead_id, instancia, numero, conteudo, status, imagem, campanha_id, pedido_id, documento) "
                          "VALUES (?, ?, ?, ?, 'enviando', ?, ?, ?, ?)",
                          (lead_id, obter("instancia"), numero, texto, imagem, campanha_id, pedido_id, documento)).lastrowid
    return mensagem(mid)


def registrar_reenvio(mid: int) -> dict:
    m = mensagem(mid)
    if m["status"] != "falha":
        raise ErroEvolution("Só mensagens com falha podem ser reenviadas.")
    _conferir(m["numero"], m["lead_id"], m["campanha_id"], m["documento"])
    with database.conexao() as con:
        con.execute("UPDATE whatsapp_mensagens SET status = 'enviando', erro = '', tentativas = tentativas + 1, "
                    "instancia = ? WHERE id = ?", (obter("instancia"), mid))
        con.execute(f"UPDATE boas_vindas SET situacao = 'enviando', enviada_em = {AGORA} WHERE mensagem_id = ?", (mid,))
    return mensagem(mid)


def concluir_envio(mid: int, mensagem_id: str = "", erro: Exception = None):
    aviso, incerto = "", False
    if erro is not None:
        aviso, incerto = str(erro), not isinstance(erro, ErroEvolution) or erro.incerto
        if incerto:
            aviso += " A mensagem pode ter sido entregue: confira no WhatsApp antes de reenviar."
    with database.conexao() as con:
        con.execute(f"UPDATE whatsapp_mensagens SET status = ?, mensagem_id = ?, erro = ?, "
                    f"enviada_em = CASE WHEN ? THEN '' ELSE {AGORA} END WHERE id = ?",
                    ("falha" if aviso else "enviada", mensagem_id, aviso, bool(aviso), mid))
        con.execute("UPDATE campanha_destinatarios SET situacao = ?, motivo = '' WHERE mensagem_id = ?",
                    ("incerta" if incerto else "falha" if aviso else "enviada", mid))
        con.execute("UPDATE boas_vindas SET situacao = ?, motivo = '' WHERE mensagem_id = ?",
                    ("incerta" if incerto else "falha" if aviso else "enviada", mid))


def recuperar_interrompidas():
    """Envio que ficou pela metade porque o programa fechou: vira falha a conferir, sem reenvio automático."""
    with database.conexao() as con:
        con.execute("UPDATE whatsapp_mensagens SET status = 'falha', erro = 'O programa fechou durante o envio. "
                    "Confira no WhatsApp antes de reenviar.' WHERE status = 'enviando'")


def mensagem(mid: int) -> dict:
    return dict(database.conexao().execute("SELECT * FROM whatsapp_mensagens WHERE id = ?", (mid,)).fetchone())


def historico(status: str = "", texto: str = "", lead_id: int = None) -> list:
    return [dict(r) for r in database.conexao().execute(
        "SELECT m.*, COALESCE(l.nome, c.nome, '') AS lead FROM whatsapp_mensagens m LEFT JOIN leads l ON l.id = m.lead_id "
        "LEFT JOIN pedidos p ON p.id = m.pedido_id LEFT JOIN clientes c ON c.id = p.cliente_id "
        "WHERE (:status = '' OR m.status = :status) AND (:lead IS NULL OR m.lead_id = :lead) AND "
        "instr(lower(m.conteudo || ' ' || m.numero || ' ' || COALESCE(l.nome, c.nome, '')), lower(:texto)) "
        "ORDER BY m.id DESC LIMIT 500", {"status": status, "lead": lead_id, "texto": texto})]


def do_pedido(pedido_id: int) -> list:
    """Envios de um pedido de venda, do mais recente para o mais antigo."""
    return [dict(r) for r in database.conexao().execute("SELECT * FROM whatsapp_mensagens WHERE pedido_id = ? ORDER BY id DESC", (pedido_id,))]


def enviadas_hoje() -> int:
    return database.conexao().execute("SELECT COUNT(*) FROM whatsapp_mensagens WHERE status = 'enviada' "
                                      "AND date(enviada_em) = date('now', 'localtime')").fetchone()[0]
