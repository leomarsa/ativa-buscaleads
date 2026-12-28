"""Permissão de cada número para receber mensagens. O registro só cresce: vale o mais recente de cada número.

Fica ligado ao número, e não ao lead: quem pediu para não receber continua bloqueado mesmo que o lead seja excluído e
encontrado de novo.
"""
import re
from datetime import date

import database
from whatsapp_api import ErroEvolution, normalizar_numero

NOVO, CONTATADO, AUTORIZOU, NAO_QUER, REMOVIDA = "novo", "contatado", "autorizou", "nao_quer", "removida"
NOMES = {NOVO: "Novo", CONTATADO: "Contatado", AUTORIZOU: "Autorizou", NAO_QUER: "Não quer receber"}
ORIGENS = ("Telefone", "E-mail", "Visita", "Resposta no WhatsApp", "A empresa nos procurou", "Outra")


def convite(empresa: str) -> str:
    return ("Olá, {nome}! " + (f"Aqui é da {empresa}. " if empresa else "") + "Encontramos o contato de vocês no Google Maps. "
            "Podemos enviar por aqui uma apresentação dos nossos serviços?\n\n"
            "Responda SIM para receber ou SAIR para não receber mais mensagens.")


def chave(numero: str) -> str:
    """Número com DDI. Celular brasileiro escrito sem o nono dígito é o mesmo contato."""
    numero = normalizar_numero(numero)
    return numero[:4] + "9" + numero[4:] if re.fullmatch(r"55\d{2}[6-9]\d{7}", numero) else numero


def atuais() -> dict:
    """Registro em vigor de cada número com permissão ou bloqueio."""
    return {r["numero"]: dict(r) for r in database.conexao().execute(
        "SELECT * FROM whatsapp_permissoes WHERE id IN (SELECT MAX(id) FROM whatsapp_permissoes GROUP BY numero) "
        "AND situacao <> 'removida' ORDER BY id DESC")}


def bloqueados() -> set:
    return {n for n, r in atuais().items() if r["situacao"] == NAO_QUER}


def contatados() -> set:
    return {chave(r[0]) for r in database.conexao().execute(
        "SELECT DISTINCT numero FROM whatsapp_mensagens WHERE status = 'enviada'")}


def conferir(numero: str, campanha: bool = False):
    """Impede o envio a quem pediu para não receber e, em campanha, também a quem não autorizou."""
    r = atuais().get(chave(numero))
    if r and r["situacao"] == NAO_QUER:
        raise ErroEvolution("Este número pediu para não receber mensagens.")
    if campanha and not (r and r["situacao"] == AUTORIZOU):
        raise ErroEvolution("Este número não tem autorização registrada para receber campanhas.")


def registrar(numeros, situacao: str, origem: str = "", data: str = "", observacao: str = "") -> int:
    """data em AAAA-MM-DD; em branco, hoje. Devolve a quantidade de números."""
    hoje = date.today().isoformat()
    try:
        data = date.fromisoformat(data or hoje).isoformat()
    except ValueError:
        raise ValueError("Informe a data no formato dia/mês/ano.") from None
    if data > hoje:
        raise ValueError("A data não pode ser futura.")
    if situacao == AUTORIZOU and origem not in ORIGENS:
        raise ValueError("Informe como a empresa autorizou.")
    numeros = dict.fromkeys(chave(n) for n in numeros)
    with database.conexao() as con:
        con.executemany("INSERT INTO whatsapp_permissoes (numero, situacao, origem, observacao, data) VALUES (?, ?, ?, ?, ?)",
                        [(n, situacao, origem, observacao.strip(), data) for n in numeros])
    return len(numeros)


def manter_bloqueios(numeros: set, observacao: str = "Bloqueio mantido ao importar um backup anterior"):
    registrar(numeros - bloqueados(), NAO_QUER, observacao=observacao)


def listar() -> list:
    """Registros em vigor, com o nome da empresa enquanto houver lead com o número."""
    nomes = {}
    for r in database.conexao().execute("SELECT nome, telefone FROM leads WHERE telefone <> '' ORDER BY id DESC"):
        try:
            nomes[chave(r["telefone"])] = r["nome"]
        except ErroEvolution:
            continue
    return [{**r, "empresa": nomes.get(n, "")} for n, r in atuais().items()]
