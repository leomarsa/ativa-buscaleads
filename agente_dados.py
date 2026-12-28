"""Tarefas programadas do Copiloto IA: regras, agenda e histórico. Quem executa é agente.py. Nenhuma mensagem é enviada:
as boas-vindas ficam prontas em boas_vindas.py, à espera de aprovação."""
import json
from datetime import date, datetime, timedelta

import boas_vindas
import busca
import campanhas_dados
import leads
import marketing_dados
from database import conexao, obter_config

UMA, DIARIA, SEMANAL = "uma", "diaria", "semanal"
REPETIR = {SEMANAL: "Toda semana", DIARIA: "Todo dia", UMA: "Uma vez"}
DIAS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
DIAS_LONGOS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")

EXECUTANDO, CONCLUIDA, INCOMPLETA, FALHOU, CANCELADA, INTERROMPIDA = (
    "Executando", "Concluída", "Incompleta", "Falhou", "Cancelada", "Interrompida")
ESPERA_RETENTATIVA = timedelta(minutes=15)
MAX_TENTATIVAS = 2                  # novas tentativas depois da primeira falha
FORMATO = "%Y-%m-%d %H:%M"


def _texto(quando: datetime) -> str:
    return quando.strftime(FORMATO) if quando else ""


# ------------------------------------------------------------ agenda
def ler_hora(texto: str) -> str:
    """Aceita 8, 8h, 8:30, 8h30 e 0830."""
    t = texto.strip().lower().replace("h", ":").strip(":")
    if t.isdigit() and len(t) in (3, 4):
        t = f"{t[:-2]}:{t[-2:]}"
    try:
        return datetime.strptime(t if ":" in t else t + ":00", "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Informe a hora no formato 08:00.") from None


def proxima(t: dict, depois: datetime):
    """O próximo horário da tarefa depois do momento dado, ou None se não há mais nenhum."""
    hora = datetime.strptime(t["hora"], "%H:%M").time()
    if t["repetir"] == UMA:
        quando = datetime.combine(date.fromisoformat(t["data"]), hora)
        return quando if quando > depois else None
    dias = range(7) if t["repetir"] == DIARIA else [int(d) for d in t["dias"]]
    return next(q for q in (datetime.combine(depois.date() + timedelta(days=n), hora) for n in range(8))
                if q > depois and q.weekday() in dias)


def quando(t: dict) -> str:
    """A agenda em uma frase curta: Toda segunda e quinta, 08:00."""
    if t["repetir"] == UMA:
        return f"Uma vez, {t['data'][8:10]}/{t['data'][5:7]}/{t['data'][:4]}, {t['hora']}"
    dias = sorted(int(d) for d in t["dias"])
    if t["repetir"] == DIARIA or len(dias) == 7:
        return f"Todo dia, {t['hora']}"
    if dias == [0, 1, 2, 3, 4]:
        return f"Segunda a sexta, {t['hora']}"
    nomes = [DIAS_LONGOS[d] for d in dias] if len(dias) < 3 else [DIAS[d].lower() for d in dias]
    lista = " e ".join(filter(None, (", ".join(nomes[:-1]), nomes[-1])))
    return f"{'Todo' if dias[0] > 4 else 'Toda'} {lista}, {t['hora']}"


# ------------------------------------------------------------ tarefas
def _completar(r) -> dict:
    t = dict(r)
    t["parametros"] = json.loads(t["parametros"])
    return t


SELECIONAR = ("SELECT t.*, COALESCE(l.nome, '') AS lista FROM agente_tarefas t LEFT JOIN listas l ON l.id = t.lista_id ")


def listar() -> list:
    """Tarefas com a última execução em ultima (dict ou None)."""
    con = conexao()
    ultimas = {r["tarefa_id"]: dict(r) for r in con.execute(
        "SELECT * FROM agente_execucoes WHERE id IN (SELECT MAX(id) FROM agente_execucoes WHERE tarefa_id IS NOT NULL GROUP BY tarefa_id)")}
    tarefas = [_completar(r) for r in con.execute(SELECIONAR + "ORDER BY t.nome COLLATE NOCASE, t.id")]
    for t in tarefas:
        t["ultima"] = ultimas.get(t["id"])
    return tarefas


def obter(tarefa_id: int):
    r = conexao().execute(SELECIONAR + "WHERE t.id = ?", (tarefa_id,)).fetchone()
    return _completar(r) if r else None


def situacao(t: dict) -> str:
    if t["ultima"] and t["ultima"]["situacao"] == EXECUTANDO:
        return EXECUTANDO
    if not t["ativa"]:
        return "Pausada"
    if t["montar_lista"] and not t["lista_id"]:
        return "Sem lista"
    if t["boas_vindas"] and not t["saudacao_id"]:
        return "Sem saudação"
    if t["proxima"]:
        return "Nova tentativa" if t["tentativas"] else "Ativa"
    return t["ultima"]["situacao"] if t["ultima"] else "Não executada"


def validar(d: dict, agora: datetime = None) -> dict:
    """d: nome, parametros (busca.Parametros), montar_lista, lista (nome), repetir, dias, data (aaaa-mm-dd), hora e, se houver,
    boas_vindas e saudacao_id.
    Devolve as colunas prontas para gravar, menos a lista."""
    p = d["parametros"]
    try:
        busca.validar(p)
    except busca.ErroBusca as exc:
        raise ValueError(str(exc)) from None
    nome = " ".join(d["nome"].split()) or f"{p.tipo} em {p.cidade}"
    if len(nome) > 80:
        raise ValueError("O nome da tarefa pode ter até 80 caracteres.")
    if d["repetir"] not in REPETIR:
        raise ValueError("Escolha quando a tarefa se repete.")
    r = {"nome": nome[:1].upper() + nome[1:], "parametros": json.dumps(p.para_dict()), "montar_lista": int(bool(d["montar_lista"])),
         "repetir": d["repetir"], "hora": ler_hora(d["hora"]), "data": d["data"] if d["repetir"] == UMA else "",
         "dias": "".join(sorted(set(d["dias"]))) if d["repetir"] == SEMANAL else ""}
    if r["repetir"] == SEMANAL and not r["dias"]:
        raise ValueError("Marque pelo menos um dia da semana.")
    if r["montar_lista"] and not d["lista"].strip():
        raise ValueError("Informe o nome da lista ou desmarque Montar a lista.")
    r["boas_vindas"], r["saudacao_id"] = int(bool(d.get("boas_vindas"))), d.get("saudacao_id") if d.get("boas_vindas") else None
    if r["boas_vindas"]:
        m = marketing_dados.obter(r["saudacao_id"]) if r["saudacao_id"] else None
        if not m:
            raise ValueError("Escolha a saudação ou desmarque Preparar as boas-vindas.")
        try:
            boas_vindas.conferir_texto(m["texto"])
        except ValueError as exc:
            raise ValueError(f"Saudação: {exc}") from None
    if not proxima(r, agora or datetime.now()):
        raise ValueError("A data e a hora já passaram. Escolha um horário futuro.")
    return r


def _lista(nome: str) -> int:
    nome = " ".join(nome.split())
    achada = next((l["id"] for l in campanhas_dados.listas() if l["nome"].casefold() == nome.casefold()), None)
    return achada or campanhas_dados.criar(nome)


def salvar(d: dict, tarefa_id: int = None, agora: datetime = None) -> int:
    """Cria ou altera. A lista é criada se ainda não existir. Salvar uma tarefa pausada não a reativa."""
    agora = agora or datetime.now()
    r = validar(d, agora)
    r["lista_id"] = _lista(d["lista"]) if r["montar_lista"] else None
    r["proxima"], r["tentativas"] = _texto(proxima(r, agora)), 0
    with conexao() as con:
        if tarefa_id:
            con.execute(f"UPDATE agente_tarefas SET {', '.join(f'{c} = ?' for c in r)} WHERE id = ?", (*r.values(), tarefa_id))
            return tarefa_id
        return con.execute(f"INSERT INTO agente_tarefas ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values())).lastrowid


def pausar(tarefa_id: int):
    with conexao() as con:
        con.execute("UPDATE agente_tarefas SET ativa = 0, tentativas = 0 WHERE id = ?", (tarefa_id,))


def ativar(tarefa_id: int, agora: datetime = None):
    """Volta a valer a partir do próximo horário: o que passou durante a pausa não é executado."""
    t = obter(tarefa_id)
    quando_ = proxima(t, agora or datetime.now())
    if not quando_:
        raise ValueError("A data desta tarefa já passou. Abra a tarefa e escolha outra data.")
    with conexao() as con:
        con.execute("UPDATE agente_tarefas SET ativa = 1, tentativas = 0, proxima = ? WHERE id = ?", (_texto(quando_), tarefa_id))


def excluir(tarefa_id: int):
    """O histórico, a lista e as empresas continuam salvos."""
    with conexao() as con:
        con.execute("DELETE FROM agente_tarefas WHERE id = ?", (tarefa_id,))


# ------------------------------------------------------------ relógio
def ligado() -> bool:
    return obter_config("agente_ligado", "1") == "1"


def reagendar(agora: datetime = None):
    """Ao religar o Copiloto e depois de importar um backup: o que ficou para trás não é executado."""
    agora = agora or datetime.now()
    with conexao() as con:
        for t in listar():
            con.execute("UPDATE agente_tarefas SET proxima = ?, tentativas = 0 WHERE id = ?", (_texto(proxima(t, agora)), t["id"]))


def primeira():
    """A tarefa ativa com o horário mais próximo, ou None."""
    r = conexao().execute("SELECT id FROM agente_tarefas WHERE ativa = 1 AND proxima <> '' ORDER BY proxima, id LIMIT 1").fetchone()
    return obter(r["id"]) if r else None


def vencida(agora: datetime):
    t = primeira()
    return t if t and t["proxima"] <= _texto(agora) else None


# ------------------------------------------------------------ execução
def comecar(t: dict, manual: bool, agora: datetime) -> int:
    """Registra o início. O próximo horário já fica marcado, para que uma queda do programa não repita a tarefa sem fim."""
    with conexao() as con:
        if not manual:
            con.execute("UPDATE agente_tarefas SET proxima = ? WHERE id = ?", (_texto(proxima(t, agora)), t["id"]))
        return con.execute("INSERT INTO agente_execucoes (tarefa_id, nome, manual, iniciada_em, situacao, lista_id) VALUES (?, ?, ?, ?, ?, ?)",
                           (t["id"], t["nome"], int(manual), agora.strftime("%Y-%m-%d %H:%M:%S"), EXECUTANDO, t["lista_id"])).lastrowid


def _tentar_de_novo(con, tarefa_id, quando_: datetime) -> bool:
    t = con.execute("SELECT ativa, tentativas, proxima FROM agente_tarefas WHERE id = ?", (tarefa_id,)).fetchone()
    if not t or not t["ativa"]:
        return False
    if t["tentativas"] >= MAX_TENTATIVAS:
        con.execute("UPDATE agente_tarefas SET tentativas = 0 WHERE id = ?", (tarefa_id,))
        return False
    con.execute("UPDATE agente_tarefas SET tentativas = tentativas + 1, proxima = ? WHERE id = ?",
                (min(filter(None, (t["proxima"], _texto(quando_)))), tarefa_id))
    return True


def terminar(execucao_id: int, situacao_: str, mensagem: str, agora: datetime, **totais) -> bool:
    """Fecha a execução. Devolve True se uma falha da agenda vai ser tentada de novo."""
    campos = {"situacao": situacao_, "terminada_em": agora.strftime("%Y-%m-%d %H:%M:%S"), **totais}
    with conexao() as con:
        e = con.execute("SELECT tarefa_id, manual FROM agente_execucoes WHERE id = ?", (execucao_id,)).fetchone()
        de_novo = False
        if not e["manual"]:
            if situacao_ in (FALHOU, INTERROMPIDA):
                de_novo = _tentar_de_novo(con, e["tarefa_id"], agora + (ESPERA_RETENTATIVA if situacao_ == FALHOU else timedelta()))
            else:
                con.execute("UPDATE agente_tarefas SET tentativas = 0 WHERE id = ?", (e["tarefa_id"],))
        if situacao_ in (FALHOU, INTERROMPIDA) and not e["manual"]:
            mensagem = f"{mensagem} {'O Copiloto vai tentar de novo.' if de_novo else 'Fica para o próximo horário.'}"
        campos["mensagem"] = mensagem
        con.execute(f"UPDATE agente_execucoes SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?", (*campos.values(), execucao_id))
    return de_novo


def recuperar(agora: datetime):
    """Ao abrir o programa: a execução que ficou aberta foi interrompida e é tentada de novo."""
    for r in conexao().execute("SELECT id FROM agente_execucoes WHERE situacao = ?", (EXECUTANDO,)).fetchall():
        terminar(r["id"], INTERROMPIDA, "O programa foi fechado durante a tarefa.", agora)


def guardar(t: dict, execucao_id: int, r: busca.Resultado, segundos: int, agora: datetime) -> dict:
    """Salva a busca, põe as empresas na lista e fecha a execução."""
    p = t["parametros"]
    s = leads.salvar_busca(p, r.linhas, r.situacao, r.mensagem, segundos)
    totais = {"busca_id": s["id"], "encontrados": s["encontrados"], "novos": s["novos"]}
    sit, mensagem = r.situacao, r.mensagem
    if t["montar_lista"] and r.situacao != CANCELADA:
        if obter_lista(t["id"]):
            totais["na_lista"] = _por_na_lista(t["id"], obter_lista(t["id"]), s["id"])
        else:
            sit, mensagem = INCOMPLETA, "A lista da tarefa foi excluída. Abra a tarefa e escolha outra."
    if t["boas_vindas"] and r.situacao != CANCELADA:
        try:
            totais["boas_vindas"] = boas_vindas.preparar(t, _para_receber(t, s["id"]), agora)
        except ValueError as exc:
            sit, mensagem = INCOMPLETA, f"{mensagem} Boas-vindas não preparadas: {exc}".strip()
    terminar(execucao_id, sit, mensagem, agora, **totais)
    return {"situacao": sit, "mensagem": mensagem, "na_lista": 0, "boas_vindas": 0, **totais}


def _para_receber(t: dict, busca_id: int) -> list:
    """As empresas da busca. Quando a tarefa monta uma lista, só as que estão nela: quem foi retirado não recebe."""
    empresas = leads.listar(busca_id)
    if not t["montar_lista"]:
        return empresas
    na_lista = {r[0] for r in conexao().execute("SELECT lead_id FROM lista_leads WHERE lista_id = ?", (obter_lista(t["id"]),))}
    return [e for e in empresas if e["id"] in na_lista]


def obter_lista(tarefa_id: int):
    r = conexao().execute("SELECT lista_id FROM agente_tarefas WHERE id = ?", (tarefa_id,)).fetchone()
    return r["lista_id"] if r else None


def _por_na_lista(tarefa_id: int, lista_id: int, busca_id: int) -> int:
    """Entram as empresas que esta tarefa ainda não pôs na lista. Quem foi retirado da lista não volta."""
    con = conexao()
    vistos = {r[0] for r in con.execute("SELECT lead_id FROM agente_vistos WHERE tarefa_id = ? AND lista_id = ?", (tarefa_id, lista_id))}
    ids = {l["id"] for l in leads.listar(busca_id)}
    novas = campanhas_dados.adicionar(lista_id, ids - vistos)["novas"]
    na_lista = {r[0] for r in con.execute("SELECT lead_id FROM lista_leads WHERE lista_id = ?", (lista_id,))}
    with con:
        con.executemany("INSERT OR IGNORE INTO agente_vistos VALUES (?, ?, ?)", [(tarefa_id, lista_id, i) for i in ids & na_lista])
    return novas


# ------------------------------------------------------------ histórico
def execucoes(limite: int = 300) -> list:
    return [dict(r) for r in conexao().execute("SELECT * FROM agente_execucoes ORDER BY id DESC LIMIT ?", (limite,))]


def totais_desde(dia: date) -> tuple:
    """(empresas novas, empresas postas em listas)."""
    return tuple(conexao().execute("SELECT COALESCE(SUM(novos), 0), COALESCE(SUM(na_lista), 0) FROM agente_execucoes WHERE iniciada_em >= ?",
                                   (dia.isoformat(),)).fetchone())
