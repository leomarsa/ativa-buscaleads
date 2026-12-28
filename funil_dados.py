"""Funil de vendas: etapas, próxima ação, histórico e desfecho de cada negociação (SQLite). Use somente na thread principal.

Cada empresa tem no máximo uma negociação aberta. Toda negociação aberta tem uma próxima ação com data.
"""
import re
from datetime import date, datetime, timedelta

import leads
import permissoes
import whatsapp_dados
from database import conexao

ETAPAS = {"a_contatar": "A contatar", "contatado": "Contatado", "em_conversa": "Em conversa", "diagnostico": "Diagnóstico",
          "proposta": "Proposta"}
GANHO, PERDIDO = "ganho", "perdido"
DESFECHOS = {GANHO: "Ganho", PERDIDO: "Perdido"}
NAO_RECEBER = "Pediu para não receber"
MOTIVOS = ("Sem resposta", "Preço", "Sem necessidade", "Concorrente", "Momento errado", NAO_RECEBER)
PRIMEIRO_CONTATO = "Primeiro contato"
# etapa -> (próxima ação sugerida, em quantos dias)
SUGESTOES = {"a_contatar": (PRIMEIRO_CONTATO, 0), "contatado": ("Ligar", 3), "em_conversa": ("Marcar reunião ou visita", 1),
             "diagnostico": ("Fazer reunião ou visita", 2), "proposta": ("Confirmar recebimento da proposta", 2)}
ACOES = (PRIMEIRO_CONTATO, "Ligar", "Última tentativa por e-mail", "Enviar informações", "Marcar reunião ou visita",
         "Fazer reunião ou visita", "Montar proposta", "Confirmar recebimento da proposta", "Tirar dúvidas", "Pedir decisão")
ACOES_CLIENTE = ("Conferir satisfação", "Pedir indicação", "Oferecer outro serviço")
CANAIS = ("Telefone", "WhatsApp", "E-mail", "Visita ou reunião")
RESULTADOS = ("Demonstrou interesse", "Sem resposta", "Pediu para falar depois", "Pediu informações", "Pediu proposta",
              "Mensagem enviada")
DIAS_RETORNO_PERDIDO, DIAS_RETORNO_GANHO, DIAS_VALIDADE = 90, 30, 15
POR_DIA, MAX_POR_DIA = 5, 50
DADOS = ("servico", "valor", "validade", "contato", "decisor", "necessidade", "prazo")


class ErroFunil(ValueError):
    pass


# ------------------------------------------------------------ datas e valores
def ler_data(texto: str) -> str:
    """dd/mm/aaaa para aaaa-mm-dd."""
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        raise ErroFunil("Informe a data no formato dia/mês/ano.") from None


def mostrar_data(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else ""


def ler_hora(texto: str) -> str:
    if not texto.strip():
        return ""
    try:
        return f"{datetime.strptime(texto.strip(), '%H:%M'):%H:%M}"
    except ValueError:
        raise ErroFunil("Informe a hora no formato 14:00, ou deixe em branco.") from None


def ler_valor(texto: str):
    """Valor em reais para centavos. Em branco: None."""
    limpo = re.sub(r"^R\$|\s", "", texto.strip())
    if not limpo:
        return None
    if not re.fullmatch(r"(\d{1,9}|\d{1,3}(\.\d{3}){1,2})(,\d{1,2})?", limpo):
        raise ErroFunil("Informe o valor no formato 1.500,00.")
    inteiro, _, centavos = limpo.replace(".", "").partition(",")
    return int(inteiro) * 100 + int(centavos.ljust(2, "0") or 0)


def mostrar_valor(centavos) -> str:
    if centavos is None:
        return ""
    reais = f"{centavos // 100:,}".replace(",", ".")
    return f"R$ {reais}" + (f",{centavos % 100:02d}" if centavos % 100 else "")


def dia_util(d: date) -> date:
    """O próprio dia ou, no fim de semana, a segunda-feira seguinte."""
    return d + timedelta(days=max(0, 7 - d.weekday()) if d.weekday() > 4 else 0)


def daqui_a(dias: int) -> str:
    return dia_util(date.today() + timedelta(days=dias)).isoformat()


def atraso(o: dict) -> int:
    """Dias desde a data da próxima ação; negativo quando ela ainda não chegou."""
    return (date.today() - date.fromisoformat(o["acao_data"])).days


def quando(o: dict) -> str:
    """Data da próxima ação em palavras."""
    if not o["acao_data"]:
        return ""
    dias = atraso(o)
    if dias > 0:
        return f"atrasada {dias} dia{'s' if dias > 1 else ''}"
    dia = {0: "hoje", -1: "amanhã"}.get(dias) or (mostrar_data(o["acao_data"])[:5 if o["acao_data"][:4] == str(date.today().year)
                                                                                else 10])
    return dia + (f", {o['acao_hora']}" if o["acao_hora"] else "")


# ------------------------------------------------------------ serviços
def servicos() -> list:
    """Os serviços ativos do cadastro (tela Serviços) marcados para o funil."""
    return [r[0] for r in conexao().execute("SELECT nome FROM servicos WHERE ativo = 1 AND no_funil = 1 ORDER BY nome COLLATE NOCASE")]


def servico_sugerido() -> str:
    """O último serviço levado ao funil, se ele ainda está na lista."""
    r, nomes = conexao().execute("SELECT servico FROM oportunidades ORDER BY id DESC LIMIT 1").fetchone(), servicos()
    return r[0] if r and r[0] in nomes else ""


# ------------------------------------------------------------ consultas
_CAMPOS = ("SELECT o.*, l.nome, l.telefone, l.email, l.site, l.categoria, l.endereco, l.cidade, l.uf, l.nota, l.avaliacoes, "
           "l.link_maps, COALESCE((SELECT e.texto FROM oportunidade_eventos e WHERE e.oportunidade_id = o.id AND e.texto <> '' "
           "ORDER BY e.id DESC LIMIT 1), '') AS ultima_nota FROM oportunidades o JOIN leads l ON l.id = o.lead_id ")


def abertas() -> list:
    """Em ordem de urgência."""
    return [dict(r) for r in conexao().execute(
        _CAMPOS + "WHERE o.desfecho = '' ORDER BY o.acao_data, o.acao_hora = '', o.acao_hora, l.nome COLLATE NOCASE")]


def encerradas() -> list:
    return [dict(r) for r in conexao().execute(_CAMPOS + "WHERE o.desfecho <> '' ORDER BY o.encerrada_em DESC, o.id DESC")]


def obter(oid: int) -> dict:
    r = conexao().execute(_CAMPOS + "WHERE o.id = ?", (oid,)).fetchone()
    if r is None:
        raise ErroFunil("Esta empresa não está mais no funil.")
    return dict(r)


def total_abertas() -> int:
    return conexao().execute("SELECT COUNT(*) FROM oportunidades WHERE desfecho = ''").fetchone()[0]


def historico(o: dict) -> list:
    """Do mais novo para o mais antigo: o que foi registrado no funil e as mensagens de WhatsApp da empresa."""
    con = conexao()
    r = [(e["criado_em"], 2, e["id"], e["titulo"], e["texto"]) for e in con.execute(
        "SELECT * FROM oportunidade_eventos WHERE oportunidade_id = ?", (o["id"],))]
    r += [(m["criada_em"], 0, m["id"], {"enviada": "WhatsApp enviado", "falha": "WhatsApp com falha"}.get(
        m["status"], "WhatsApp em envio"), m["conteudo"])
        for m in con.execute("SELECT * FROM whatsapp_mensagens WHERE lead_id = ?", (o["lead_id"],))]
    numero = whatsapp_dados.numero_verificavel(o["telefone"])
    if numero:
        r += [(m["recebida_em"], 1, m["id"], "Resposta no WhatsApp", m["texto"]) for m in con.execute(
            "SELECT * FROM whatsapp_recebidas WHERE numero = ?", (permissoes.chave(numero),))]
    return [{"em": em, "titulo": titulo, "texto": texto} for em, _, _, titulo, texto in sorted(r, reverse=True)]


# ------------------------------------------------------------ entrada
def prever(ids, inicio: str, por_dia: int) -> dict:
    """Quem entra e em que dia, sem gravar: {"entram": [(lead_id, data)], "no_funil", "bloqueadas", "dias": {data: n}}."""
    if not 1 <= por_dia <= MAX_POR_DIA:
        raise ErroFunil(f"Informe de 1 a {MAX_POR_DIA} contatos por dia.")
    dia, ids = dia_util(date.fromisoformat(inicio)), set(ids)
    if dia < date.today():
        raise ErroFunil("A data de início já passou.")
    con = conexao()
    no_funil = {r[0] for r in con.execute("SELECT lead_id FROM oportunidades WHERE desfecho = ''")}
    marcados = dict(con.execute("SELECT acao_data, COUNT(*) FROM oportunidades WHERE desfecho = '' AND etapa = 'a_contatar' "
                                "GROUP BY acao_data").fetchall())
    recusaram = {r[0] for r in con.execute("SELECT lead_id FROM oportunidades WHERE motivo = ?", (NAO_RECEBER,))}
    bloqueados, r = permissoes.bloqueados(), {"entram": [], "no_funil": 0, "bloqueadas": 0, "dias": {}}
    for lead in leads.listar():
        if lead["id"] not in ids:
            continue
        numero = whatsapp_dados.numero_verificavel(lead["telefone"])
        if lead["id"] in no_funil:
            r["no_funil"] += 1
        elif lead["id"] in recusaram or numero and permissoes.chave(numero) in bloqueados:
            r["bloqueadas"] += 1
        else:
            while marcados.get(dia.isoformat(), 0) >= por_dia:
                dia = dia_util(dia + timedelta(days=1))
            iso = dia.isoformat()
            marcados[iso] = marcados.get(iso, 0) + 1
            r["dias"][iso] = r["dias"].get(iso, 0) + 1
            r["entram"].append((lead["id"], iso))
    return r


def adicionar(ids, servico: str, inicio: str, por_dia: int) -> dict:
    r = prever(ids, inicio, por_dia)
    with conexao() as con:
        for lead_id, dia in r["entram"]:
            oid = con.execute("INSERT INTO oportunidades (lead_id, servico, acao, acao_data) VALUES (?, ?, ?, ?)",
                              (lead_id, " ".join(servico.split()), PRIMEIRO_CONTATO, dia)).lastrowid
            _evento(con, oid, "Entrou no funil", para="a_contatar")
    return r


def _evento(con, oid, titulo, texto="", de="", para=""):
    con.execute("INSERT INTO oportunidade_eventos (oportunidade_id, titulo, texto, de, para) VALUES (?, ?, ?, ?, ?)",
                (oid, titulo, texto.strip(), de, para))


# ------------------------------------------------------------ andamento
def _aberta(oid: int) -> dict:
    o = obter(oid)
    if o["desfecho"]:
        raise ErroFunil("Esta negociação já foi encerrada.")
    return o


def _acao(acao: str, data: str, hora: str = "") -> tuple:
    acao = " ".join(acao.split())
    if not acao:
        raise ErroFunil("Informe a próxima ação.")
    try:
        data = date.fromisoformat(data).isoformat()
    except ValueError:
        raise ErroFunil("Informe a data da próxima ação.") from None
    if data < date.today().isoformat():
        raise ErroFunil("A data da próxima ação já passou.")
    return acao, data, hora


def _mudar(oid, etapa, acao, titulo, texto):
    """Grava etapa, próxima ação e histórico em uma transação."""
    o = _aberta(oid)
    if etapa not in ETAPAS:
        raise ErroFunil("Escolha a etapa.")
    mudou = etapa != o["etapa"]
    if mudou:
        titulo = " · ".join(t for t in (titulo, f"{ETAPAS[o['etapa']]} para {ETAPAS[etapa]}") if t)
    with conexao() as con:
        con.execute("UPDATE oportunidades SET etapa = ?, acao = ?, acao_data = ?, acao_hora = ? WHERE id = ?", (etapa, *acao, oid))
        if titulo:
            _evento(con, oid, titulo, texto, o["etapa"] if mudou else "", etapa if mudou else "")


def registrar_contato(oid: int, canal: str, resultado: str, texto: str, etapa: str, acao: str, data: str, hora: str = ""):
    if canal not in CANAIS:
        raise ErroFunil("Escolha o canal do contato.")
    if not resultado.strip():
        raise ErroFunil("Informe o resultado do contato.")
    if etapa == "a_contatar":
        raise ErroFunil("Depois de um contato, a empresa fica pelo menos em Contatado.")
    _mudar(oid, etapa, _acao(acao, data, hora), f"{canal}: {resultado.strip()}", texto)


def mudar_etapa(oid: int, etapa: str, acao: str, data: str, hora: str = ""):
    """Sem mudar a etapa, só troca a próxima ação, e isso não vai para o histórico."""
    _mudar(oid, etapa, _acao(acao, data, hora), "", "")


def anotar(oid: int, texto: str):
    if not texto.strip():
        raise ErroFunil("Escreva a anotação.")
    obter(oid)
    with conexao() as con:
        _evento(con, oid, "Anotação", texto)


def editar(oid: int, **valores):
    """valor em centavos ou None; validade em AAAA-MM-DD ou em branco."""
    if set(valores) - set(DADOS):
        raise ValueError("Campo desconhecido.")
    o = obter(oid)
    novos = {k: " ".join(v.split()) if isinstance(v, str) else v for k, v in valores.items()}
    if o["desfecho"] == GANHO and "valor" in novos and novos["valor"] is None:
        raise ErroFunil("Uma venda precisa ter o valor.")
    if novos:
        with conexao() as con:
            con.execute(f"UPDATE oportunidades SET {', '.join(f'{k} = :{k}' for k in novos)} WHERE id = :id", {**novos, "id": oid})


# ------------------------------------------------------------ encerramento
def ganhar(oid: int, servico: str, valor, data: str, acao: str, retorno: str):
    """data: dia da venda. acao e retorno: quando rever o cliente."""
    o = _aberta(oid)
    if not servico.strip():
        raise ErroFunil("Informe o serviço vendido.")
    if not valor:
        raise ErroFunil("Informe o valor fechado.")
    if data > date.today().isoformat():
        raise ErroFunil("A data da venda não pode ser futura.")
    if data < o["criada_em"][:10]:
        raise ErroFunil("A data da venda é anterior à entrada da empresa no funil.")
    acao = _acao(acao, retorno)
    with conexao() as con:
        con.execute("UPDATE oportunidades SET desfecho = 'ganho', motivo = '', servico = ?, valor = ?, acao = ?, acao_data = ?, "
                    "acao_hora = ?, encerrada_em = ? WHERE id = ?", (" ".join(servico.split()), valor, *acao, data, oid))
        _evento(con, oid, "Venda fechada", f"{' '.join(servico.split())}, {mostrar_valor(valor)}", o["etapa"], GANHO)


def perder(oid: int, motivo: str, texto: str = "", retorno: str = ""):
    """retorno em branco: a empresa não volta. Quem pediu para não receber nunca volta, e o número fica bloqueado."""
    o = _aberta(oid)
    if motivo not in MOTIVOS:
        raise ErroFunil("Escolha o motivo.")
    if motivo == NAO_RECEBER:
        retorno = ""
        numero = whatsapp_dados.numero_verificavel(o["telefone"])
        if numero:                      # o bloqueio entra antes: se algo falhar depois, ele já vale
            permissoes.manter_bloqueios({permissoes.chave(numero)}, "Marcado no funil de vendas")
    acao = _acao("Retomar o contato", retorno) if retorno else ("", "", "")
    with conexao() as con:
        con.execute("UPDATE oportunidades SET desfecho = 'perdido', motivo = ?, acao = ?, acao_data = ?, acao_hora = ?, "
                    "encerrada_em = date('now', 'localtime') WHERE id = ?", (motivo, *acao, oid))
        _evento(con, oid, f"Perdido: {motivo}", texto, o["etapa"], PERDIDO)


def mudar_retorno(oid: int, acao: str, data: str):
    o = obter(oid)
    if not o["desfecho"]:
        raise ErroFunil("Esta negociação ainda está aberta.")
    if o["motivo"] == NAO_RECEBER:
        raise ErroFunil("Esta empresa pediu para não receber contato.")
    with conexao() as con:
        con.execute("UPDATE oportunidades SET acao = ?, acao_data = ?, acao_hora = ? WHERE id = ?", (*_acao(acao, data), oid))


def trazer_de_volta(oid: int) -> int:
    """Abre uma negociação nova para a mesma empresa. A encerrada continua no histórico, sem data de retorno."""
    o = obter(oid)
    if not o["desfecho"]:
        raise ErroFunil("Esta empresa já está no funil.")
    p = prever([o["lead_id"]], daqui_a(0), MAX_POR_DIA)
    if p["no_funil"]:
        raise ErroFunil("Esta empresa já tem uma negociação aberta.")
    if p["bloqueadas"]:
        raise ErroFunil("Esta empresa pediu para não receber contato.")
    with conexao() as con:
        novo = con.execute("INSERT INTO oportunidades (lead_id, servico, contato, decisor, necessidade, acao, acao_data) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)", (o["lead_id"], o["servico"], o["contato"], o["decisor"],
                                                            o["necessidade"], PRIMEIRO_CONTATO, daqui_a(0))).lastrowid
        con.execute("UPDATE oportunidades SET acao = '', acao_data = '', acao_hora = '' WHERE id = ?", (oid,))
        _evento(con, novo, "Voltou ao funil", f"Negociação anterior: {DESFECHOS[o['desfecho']]}"
                + (f", {o['motivo']}" if o["motivo"] else "") + f", em {mostrar_data(o['encerrada_em'])}", para="a_contatar")
    return novo


def retirar(oid: int):
    """Para quem entrou por engano: apaga a negociação e o histórico dela. O lead continua salvo."""
    with conexao() as con:
        con.execute("DELETE FROM oportunidades WHERE id = ?", (oid,))
