"""Boas-vindas do Copiloto IA: mensagens preparadas para empresas novas, que só saem depois da aprovação da pessoa (SQLite).

Cada número recebe no máximo uma vez, mesmo que a empresa apareça em outra busca. Quem envia é fila.py.
Use somente na thread principal.
"""
from datetime import datetime, timedelta

import disparos
import marketing_dados as M
import permissoes as P
import whatsapp_dados as D
from database import conexao, obter_config, salvar_config, salvar_configs
from whatsapp_api import ErroEvolution

PENDENTE, APROVADA, ENVIANDO, ENVIADA, FALHA, INCERTA, RECUSADA, FORA = (
    "pendente", "aprovada", "enviando", "enviada", "falha", "incerta", "recusada", "fora")
NOMES = {PENDENTE: "Para aprovar", APROVADA: "Na fila", ENVIANDO: "Enviando", ENVIADA: "Enviada", FALHA: "Falha", INCERTA: "Conferir",
         RECUSADA: "Recusada", FORA: "Fora"}
LIMITE_DIA = 10                     # por aprovação e por dia, decisão do dono do programa
REGRA = {"inicio": "2026-01-01", "dias": "01234", "hora_inicio": "09:00", "hora_fim": "17:00", "limite_dia": LIMITE_DIA, "intervalo_min": 5}
SAIDAS_ULTIMAS, SAIDAS_MAXIMO = 20, 3       # três SAIR nas últimas vinte param o envio
FORMATO = disparos.FORMATO


def _todos(sql, args=()):
    return [dict(r) for r in conexao().execute(sql, args)]


# ------------------------------------------------------------ texto
def conferir_texto(texto: str):
    """Regras do texto, sem depender de uma empresa. Levanta ValueError."""
    if not texto.strip():
        raise ValueError("Escreva a mensagem.")
    if len(texto) > disparos.LIMITE_TEXTO:
        raise ValueError(f"O texto pode ter até {disparos.LIMITE_TEXTO} caracteres.")
    if not M.oferece_saida(texto):
        raise ValueError("A mensagem precisa oferecer a saída. Inclua: " + M.PEDIDO_SAIR)
    M.montar_saudacao(texto, {"nome": "x", "cidade": "x", "categoria": "x"})


def texto_final(texto: str, quando: datetime) -> str:
    """{saudacao} só é trocada no envio, porque depende da hora."""
    return texto.replace("{saudacao}", M.periodo(quando.hour))


# ------------------------------------------------------------ quem pode receber
def _impedimentos():
    """Função (chave, número, lead_id) que devolve por que a empresa não pode receber, ou texto vazio."""
    con, atuais, verificados = conexao(), P.atuais(), D.verificados()
    contatados, clientes = set(), set()
    for r in con.execute("SELECT DISTINCT numero FROM whatsapp_mensagens"):
        contatados.add(P.chave(r[0]))
    for r in con.execute("SELECT telefone, celular FROM clientes"):
        clientes |= {P.chave(n) for n in map(D.numero_verificavel, r) if n}
    leads_clientes = {r[0] for r in con.execute("SELECT lead_id FROM clientes WHERE lead_id IS NOT NULL")}
    no_funil = {r[0] for r in con.execute("SELECT lead_id FROM oportunidades")}

    def motivo(chave, numero, lead_id):
        permissao = atuais.get(chave, {}).get("situacao")
        return ("Lead excluído" if lead_id is None else "Não quer receber" if permissao == P.NAO_QUER else
                "Já autorizou" if permissao == P.AUTORIZOU else "Já contatada" if chave in contatados else
                "Já é cliente" if chave in clientes or lead_id in leads_clientes else "Já está no funil" if lead_id in no_funil else
                "Sem WhatsApp" if verificados.get(numero) is False else "")
    return motivo


def preparar(tarefa: dict, empresas: list, agora: datetime) -> int:
    """Deixa para aprovar as empresas que podem receber. Nada é enviado. Devolve quantas entraram."""
    m = M.obter(tarefa["saudacao_id"]) if tarefa["saudacao_id"] else None
    if not m:
        raise ValueError("A saudação da tarefa foi excluída. Abra a tarefa e escolha outra.")
    conferir_texto(m["texto"])
    motivo, novas = _impedimentos(), []
    vistos = {r[0] for r in conexao().execute("SELECT chave FROM boas_vindas")}
    for e in empresas:
        numero = D.numero_verificavel(e["telefone"])
        chave = P.chave(numero) if numero else ""
        if not chave or chave in vistos or motivo(chave, numero, e["id"]):
            continue
        try:
            texto = M.montar_saudacao(m["texto"], e, manter_hora=True)
        except ValueError:          # falta um dado que o texto usa
            continue
        vistos.add(chave)
        novas.append((tarefa["id"], tarefa["nome"], e["id"], e["nome"], numero, chave, texto, agora.strftime(FORMATO)))
    with conexao() as con:
        con.executemany("INSERT INTO boas_vindas (tarefa_id, tarefa, lead_id, empresa, numero, chave, texto, criada_em) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", novas)
    return len(novas)


def revisar():
    """Tira de Para aprovar quem deixou de ser empresa nova: já foi contatada, virou cliente, pediu para sair."""
    motivo = _impedimentos()
    fora = [(m, b["id"]) for b in _todos("SELECT * FROM boas_vindas WHERE situacao = 'pendente'")
            if (m := motivo(b["chave"], b["numero"], b["lead_id"]))]
    with conexao() as con:
        con.executemany("UPDATE boas_vindas SET situacao = 'fora', motivo = ? WHERE id = ?", fora)


# ------------------------------------------------------------ listas da tela
FILTROS = {"Para aprovar": (PENDENTE,), "Na fila": (APROVADA, ENVIANDO), "Enviadas": (ENVIADA, INCERTA), "Não enviadas": (FALHA, RECUSADA, FORA)}


def listar(filtro: str) -> list:
    sits = FILTROS[filtro]
    ordem = "b.id" if filtro in ("Para aprovar", "Na fila") else "b.enviada_em DESC, b.id DESC"
    return _todos("SELECT b.*, COALESCE(l.site, '') AS site, COALESCE(m.erro, '') AS erro FROM boas_vindas b "
                  "LEFT JOIN leads l ON l.id = b.lead_id LEFT JOIN whatsapp_mensagens m ON m.id = b.mensagem_id "
                  f"WHERE b.situacao IN ({', '.join('?' * len(sits))}) ORDER BY {ordem}", sits)


def contagem() -> dict:
    por = {r[0]: r[1] for r in conexao().execute("SELECT situacao, COUNT(*) FROM boas_vindas GROUP BY situacao")}
    return {f: sum(por.get(s, 0) for s in sits) for f, sits in FILTROS.items()}


def respostas_abertas() -> int:
    """Empresas que responderam outra coisa além de SIM e SAIR e ainda esperam uma decisão."""
    atuais = P.atuais()
    return sum(1 for r in conexao().execute("SELECT chave FROM boas_vindas WHERE resposta = 'respondeu'") if r[0] not in atuais)


def editar(bid: int, texto: str):
    texto = texto.strip()
    conferir_texto(texto)
    outros = [c for c in disparos.campos_usados(texto) if c != "saudacao"]
    if outros:
        raise ValueError("Esta mensagem é de uma empresa só. Escreva o dado no lugar de {" + outros[0] + "}.")
    with conexao() as con:
        con.execute("UPDATE boas_vindas SET texto = ? WHERE id = ? AND situacao = 'pendente'", (texto, bid))


def recusar(ids):
    """Não recebem, nem voltam em outra busca."""
    with conexao() as con:
        con.executemany("UPDATE boas_vindas SET situacao = 'recusada', motivo = 'Recusada por você' WHERE id = ? AND situacao = 'pendente'",
                        [(i,) for i in ids])


def devolver(ids):
    """Uma recusada volta para aprovar."""
    with conexao() as con:
        con.executemany("UPDATE boas_vindas SET situacao = 'pendente', motivo = '' WHERE id = ? AND situacao = 'recusada'", [(i,) for i in ids])


# ------------------------------------------------------------ teste para o próprio número
def registrar_teste(mensagem_id: int):
    """mensagem_id: envio para um número autorizado, que a pessoa confirmou ter recebido."""
    salvar_config("boas_vindas_teste", mensagem_id)


def teste():
    """A mensagem de teste em vigor, ou None. Trocar de instância pede outro teste."""
    r = conexao().execute("SELECT * FROM whatsapp_mensagens WHERE id = ? AND status = 'enviada' AND instancia = ?",
                          (int(obter_config("boas_vindas_teste") or 0), D.obter("instancia"))).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------ aprovação
def na_fila() -> int:
    return conexao().execute("SELECT COUNT(*) FROM boas_vindas WHERE situacao = 'aprovada'").fetchone()[0]


def ritmo(agora: datetime) -> tuple:
    """(última boas-vinda, quantas no dia)."""
    r = conexao().execute("SELECT MAX(enviada_em) AS ultima, COALESCE(SUM(date(enviada_em) = ?), 0) AS hoje FROM boas_vindas "
                          "WHERE enviada_em <> ''", (agora.date().isoformat(),)).fetchone()
    return datetime.strptime(r["ultima"], FORMATO) if r["ultima"] else None, r["hoje"]


def proximo_horario(agora: datetime) -> datetime:
    """Quando a próxima pode sair, também com um minuto depois de qualquer campanha: o número é o mesmo."""
    ultima, hoje = ritmo(agora)
    campanha = disparos.ritmo()[0]
    if campanha:
        agora = max(agora, campanha + timedelta(minutes=1))
    return disparos.proximo_horario(REGRA, agora, ultima, hoje)


def previsao(quantidade: int, agora: datetime) -> list:
    """Horários previstos das próximas mensagens, se nada interromper, já contando as que estão na fila."""
    ultima, hoje = ritmo(agora)
    r, t, n = [], proximo_horario(agora), hoje
    n = n if t.date() == agora.date() else 0
    for _ in range(na_fila() + quantidade):
        r.append(t)
        n += 1
        seguinte = disparos.proximo_horario(REGRA, t, t, n)
        n = n if seguinte.date() == t.date() else 0
        t = seguinte
    return r[len(r) - quantidade:] if quantidade else []


def conferir_aprovacao(ids) -> list:
    """Tudo o que pode ser conferido sem o servidor. Devolve as mensagens que podem ser aprovadas."""
    if obter_config("agente_ligado", "1") != "1":
        raise ValueError("O Copiloto está desligado. Ligue na aba Tarefas para enviar as boas-vindas.")
    if not D.configurado() or not D.ativo():
        raise ValueError("Configure e ative a integração na tela WhatsApp Connect.")
    if not teste():
        raise ValueError("Antes do primeiro lote, envie um teste para o seu próprio número com o botão Enviar teste.")
    revisar()
    ids = set(ids)
    r = [b for b in listar("Para aprovar") if b["id"] in ids]
    if not r:
        raise ValueError("Marque pelo menos uma empresa.")
    if na_fila() + len(r) > LIMITE_DIA:
        espera = f" Já há {na_fila()} na fila." if na_fila() else ""
        raise ValueError(f"Cada aprovação libera até {LIMITE_DIA} mensagens.{espera} Desmarque algumas empresas.")
    for b in r:
        conferir_texto(b["texto"])
    return r


def aprovar(mensagens: list) -> int:
    """Põe na fila o que a pessoa viu e aprovou. Uma mensagem alterada depois disso fica de fora."""
    total = conexao().execute("SELECT COUNT(*) FROM boas_vindas WHERE resposta = 'saiu'").fetchone()[0]
    revisar()
    with conexao() as con:
        n = sum(con.execute("UPDATE boas_vindas SET situacao = 'aprovada', aprovada_em = datetime('now', 'localtime') "
                            "WHERE id = ? AND texto = ? AND situacao = 'pendente'", (b["id"], b["texto"])).rowcount for b in mensagens)
    salvar_configs({"boas_vindas_aviso": "", "boas_vindas_saidas": total})
    return n


def parar(motivo: str = "") -> int:
    """O que ainda não saiu volta para aprovar. Devolve quantas."""
    with conexao() as con:
        n = con.execute("UPDATE boas_vindas SET situacao = 'pendente', aprovada_em = '' WHERE situacao = 'aprovada'").rowcount
    if n:
        salvar_config("boas_vindas_aviso", motivo)
    return n


def aviso() -> str:
    return obter_config("boas_vindas_aviso")


# ------------------------------------------------------------ envio
def excesso_de_saidas() -> bool:
    total = conexao().execute("SELECT COUNT(*) FROM boas_vindas WHERE resposta = 'saiu'").fetchone()[0]
    ultimas = conexao().execute("SELECT COALESCE(SUM(resposta = 'saiu'), 0) FROM (SELECT resposta FROM boas_vindas WHERE enviada_em <> '' "
                                "ORDER BY enviada_em DESC, id DESC LIMIT ?)", (SAIDAS_ULTIMAS,)).fetchone()[0]
    return ultimas >= SAIDAS_MAXIMO and total > int(obter_config("boas_vindas_saidas") or 0)


def registrar_proxima(agora: datetime):
    """Mensagem registrada e pronta para sair, ou None se a fila acabou. Tudo é conferido de novo aqui."""
    motivo = _impedimentos()
    for b in _todos("SELECT * FROM boas_vindas WHERE situacao = 'aprovada' ORDER BY aprovada_em, id"):
        porque = motivo(b["chave"], b["numero"], b["lead_id"])
        # marca antes de registrar: se o programa cair aqui, a mensagem não sai duas vezes
        with conexao() as con:
            minha = con.execute("UPDATE boas_vindas SET situacao = ?, motivo = ?, enviada_em = ? WHERE id = ? AND situacao = 'aprovada'",
                                ("fora", porque, "", b["id"]) if porque else ("enviando", "", agora.strftime(FORMATO), b["id"])).rowcount
        if porque or not minha:
            continue
        try:
            m = D.registrar_envio(b["numero"], texto_final(b["texto"], agora), b["lead_id"])
        except ErroEvolution as exc:
            with conexao() as con:
                con.execute("UPDATE boas_vindas SET situacao = 'fora', motivo = ?, enviada_em = '' WHERE id = ?", (str(exc), b["id"]))
            continue
        with conexao() as con:
            con.execute("UPDATE boas_vindas SET mensagem_id = ? WHERE id = ?", (m["id"], b["id"]))
        return m
    return None


def recuperar():
    """Ao abrir o programa: envio cortado no meio fica para conferir, e o que não saiu espera nova aprovação."""
    with conexao() as con:
        con.execute("UPDATE boas_vindas SET situacao = 'incerta', motivo = 'O programa fechou durante o envio' WHERE situacao = 'enviando'")
    parar("O programa foi fechado antes de enviar tudo.")


# ------------------------------------------------------------ backup
def decididas() -> list:
    """Quem já recebeu ou foi recusado, para uma cópia antiga do banco não repetir o contato."""
    return _todos("SELECT tarefa, empresa, numero, chave, texto, situacao, motivo, resposta, criada_em, aprovada_em, enviada_em FROM boas_vindas "
                  "WHERE situacao NOT IN ('pendente', 'aprovada', 'fora')")


def manter_decididas(lista: list):
    if not lista:
        return
    colunas = list(lista[0])
    with conexao() as con:
        con.executemany(f"INSERT INTO boas_vindas ({', '.join(colunas)}) VALUES ({', '.join(':' + c for c in colunas)}) ON CONFLICT (chave) DO UPDATE SET "
                        "situacao = excluded.situacao, motivo = excluded.motivo, resposta = excluded.resposta, enviada_em = excluded.enviada_em", lista)
