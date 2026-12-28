"""Campanhas: conteúdo, público, regras de disparo, destinatários e respostas (SQLite). Use somente na thread principal.

A campanha só vai para números com autorização registrada. Quem responde SAIR é bloqueado em permissoes.py.
Quem envia é fila.py.
"""
import hashlib
import re
from datetime import date, datetime, time, timedelta

import campanhas_dados
import emitente
import imagens
import permissoes as P
import whatsapp_dados as D
from busca import simplificar
from database import conexao, obter_config, salvar_config
from whatsapp_api import ErroEvolution

RASCUNHO, ANDAMENTO, PAUSADA, CONCLUIDA, CANCELADA = "rascunho", "andamento", "pausada", "concluida", "cancelada"
NOMES = {RASCUNHO: "Rascunho", ANDAMENTO: "Em andamento", PAUSADA: "Pausada", CONCLUIDA: "Concluída", CANCELADA: "Encerrada"}
NOMES_DESTINO = {"fila": "Na fila", "enviando": "Enviando", "enviada": "Enviada", "falha": "Falha", "incerta": "Conferir",
                 "fora": "Não enviada"}
CAMPOS = ("nome", "cidade", "categoria")
DIAS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
LIMITE_LEGENDA, LIMITE_TEXTO = 1000, 4000
MAX_DIA, MAX_INTERVALO = 100, 60
SAIDAS_MINIMO, SAIDAS_TAXA = 20, 0.05
DIAS_RESPOSTAS = 30
SAIR = {"sair", "parar", "pare", "stop", "cancelar", "descadastrar", "remover", "nao quero receber", "nao quero mais receber",
        "nao quero receber mensagens", "nao quero mais mensagens", "nao me mande mais mensagens"}
SIM = {"sim", "sim pode", "sim pode sim", "sim pode enviar", "sim pode mandar", "sim podem enviar", "sim por favor", "sim por gentileza", "sim quero",
       "sim quero receber", "sim claro", "sim obrigado", "sim obrigada", "claro sim", "pode sim", "quero sim"}
FORMATO = "%Y-%m-%d %H:%M:%S"


def _um(sql, args=()):
    r = conexao().execute(sql, args).fetchone()
    return dict(r) if r else None


def _todos(sql, args=()):
    return [dict(r) for r in conexao().execute(sql, args)]


# ------------------------------------------------------------ campanhas
def campanhas() -> list:
    return _todos("""
        SELECT c.*, COALESCE(l.nome, '') AS lista, COUNT(d.id) AS total,
               COALESCE(SUM(d.situacao = 'fila'), 0) AS na_fila, COALESCE(SUM(d.situacao = 'enviada'), 0) AS enviadas,
               COALESCE(SUM(d.situacao IN ('falha', 'incerta')), 0) AS falhas,
               COALESCE(SUM(d.resposta <> ''), 0) AS respostas, COALESCE(SUM(d.resposta = 'saiu'), 0) AS saidas
        FROM campanhas c LEFT JOIN listas l ON l.id = c.lista_id LEFT JOIN campanha_destinatarios d ON d.campanha_id = c.id
        GROUP BY c.id ORDER BY c.id DESC""")


def campanha(cid: int) -> dict:
    return next(c for c in campanhas() if c["id"] == cid)


def em_andamento() -> dict:
    """A campanha que está sendo enviada, ou None. Só uma por vez, porque o número é um só."""
    return next((c for c in campanhas() if c["situacao"] == ANDAMENTO), None)


def nova() -> dict:
    """Valores iniciais de uma campanha ainda não gravada."""
    empresa = nome_empresa()
    return {"id": None, "nome": "", "lista_id": None, "imagem": "", "situacao": RASCUNHO, "testada": "", "teste_id": None,
            "texto": "Olá, {nome}! " + (f"Aqui é da {empresa}. " if empresa else ""), "inicio": date.today().isoformat(),
            "dias": "01234", "hora_inicio": "09:00", "hora_fim": "17:00", "limite_dia": 30, "intervalo_min": 1}


def salvar(c: dict) -> int:
    """Grava uma campanha nova ou alterada. Depois do primeiro envio, só o disparo pode mudar, e com ela pausada."""
    nome = " ".join(c["nome"].split())
    if not nome:
        raise ValueError("Informe o nome da campanha.")
    if len(nome) > 80:
        raise ValueError("O nome da campanha pode ter até 80 caracteres.")
    validar_disparo(c)
    dados = {"nome": nome, "lista_id": c["lista_id"], "texto": c["texto"].strip(), "imagem": c["imagem"],
             **{k: c[k] for k in ("inicio", "dias", "hora_inicio", "hora_fim", "limite_dia", "intervalo_min")}}
    if c["id"]:
        atual = campanha(c["id"])
        if atual["situacao"] not in (RASCUNHO, PAUSADA):
            raise ValueError("Pause a campanha antes de alterar.")
        if atual["situacao"] == PAUSADA and any(dados[k] != atual[k] for k in ("lista_id", "texto", "imagem")):
            raise ValueError("A campanha já começou. Para mudar a lista ou a mensagem, duplique a campanha.")
    with conexao() as con:
        if c["id"]:
            con.execute(f"UPDATE campanhas SET {', '.join(f'{k} = :{k}' for k in dados)} WHERE id = :id", {**dados, "id": c["id"]})
            return c["id"]
        return con.execute(f"INSERT INTO campanhas ({', '.join(dados)}) VALUES ({', '.join(':' + k for k in dados)})",
                           dados).lastrowid


def duplicar(cid: int) -> int:
    c = campanha(cid)
    return salvar({**c, "id": None, "nome": c["nome"][:70] + " (cópia)", "inicio": max(c["inicio"], date.today().isoformat())})


def excluir(cid: int):
    if campanha(cid)["situacao"] != RASCUNHO:
        raise ValueError("Só um rascunho pode ser excluído. O histórico das outras campanhas fica guardado.")
    with conexao() as con:
        con.execute("DELETE FROM campanhas WHERE id = ?", (cid,))


def _situacao(cid: int, situacao: str, motivo: str = ""):
    fim = datetime.now().strftime(FORMATO) if situacao in (CONCLUIDA, CANCELADA) else ""
    with conexao() as con:
        con.execute("UPDATE campanhas SET situacao = ?, motivo = ?, concluida_em = ? WHERE id = ?", (situacao, motivo, fim, cid))


def pausar(cid: int, motivo: str = "Pausada por você"):
    _situacao(cid, PAUSADA, motivo)


def encerrar(cid: int):
    """Quem ainda estava na fila não recebe mais."""
    with conexao() as con:
        con.execute("UPDATE campanha_destinatarios SET situacao = 'fora', motivo = 'Campanha encerrada' "
                    "WHERE campanha_id = ? AND situacao = 'fila'", (cid,))
    _situacao(cid, CANCELADA)


def concluir(cid: int):
    _situacao(cid, CONCLUIDA)


def recuperar():
    """Ao abrir o programa: envio cortado no meio fica para conferir, e a campanha espera a pessoa retomar."""
    with conexao() as con:
        con.execute("UPDATE campanha_destinatarios SET situacao = 'incerta', motivo = 'O programa fechou durante o envio' "
                    "WHERE situacao = 'enviando'")
        con.execute("UPDATE campanhas SET situacao = 'pausada', motivo = 'O programa foi fechado' WHERE situacao = 'andamento'")


# ------------------------------------------------------------ modelos
def modelos() -> list:
    """Os mesmos materiais da tela Marketing (marketing_dados.py)."""
    return _todos("SELECT * FROM modelos WHERE uso = 'campanha' ORDER BY nome COLLATE NOCASE")


def salvar_modelo(nome: str, texto: str, imagem: str):
    """Um nome que já existe é substituído. Com outra imagem, o material deixa de ter arte editável."""
    nome = " ".join(nome.split())[:80]
    if not nome:
        raise ValueError("Informe o nome do material.")
    if not texto.strip():
        raise ValueError("Escreva a mensagem antes de salvar.")
    with conexao() as con:
        con.execute("INSERT INTO modelos (nome, texto, imagem) VALUES (?, ?, ?) ON CONFLICT (uso, nome) DO UPDATE SET "
                    "texto = excluded.texto, chamada = CASE WHEN imagem = excluded.imagem THEN chamada ELSE '' END, "
                    "imagem = excluded.imagem", (nome, texto.strip(), imagem))


# ------------------------------------------------------------ mensagem
def nome_empresa() -> str:
    e = emitente.obter()
    return e["nome_fantasia"] or e["razao_social"]


def rodape() -> str:
    """Vai no fim de toda mensagem de campanha: quem envia e como sair."""
    return f"{nome_empresa()} · Responda SAIR para não receber mais mensagens.".removeprefix(" · ")


def montar(texto: str, lead: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(lead.get(m[1], m[0])), texto.strip()) + "\n\n" + rodape()


def campos_usados(texto: str) -> list:
    return list(dict.fromkeys(re.findall(r"\{(.*?)\}", texto)))


def limite(imagem: str) -> int:
    return LIMITE_LEGENDA if imagem else LIMITE_TEXTO


def validar_mensagem(c: dict):
    if not nome_empresa():
        raise ValueError("Informe o nome da empresa em Configurações, na aba Emitente. Ele identifica quem envia a mensagem.")
    if not c["texto"].strip():
        raise ValueError("Escreva a mensagem da campanha.")
    estranhos = [x for x in campos_usados(c["texto"]) if x not in CAMPOS]
    if estranhos:
        raise ValueError("Campo desconhecido: {" + estranhos[0] + "}. Use {nome}, {cidade} ou {categoria}.")
    if c["imagem"] and not imagens.existe(c["imagem"]):
        raise ValueError("O arquivo da imagem não foi encontrado. Escolha a imagem de novo.")
    if len(montar(c["texto"], {})) > limite(c["imagem"]):
        raise ValueError(f"A mensagem passa de {limite(c['imagem'])} caracteres.")


def assinatura(c: dict) -> str:
    """Muda quando muda o que a pessoa recebe. Um teste só vale para a mensagem que foi testada."""
    return hashlib.sha256("\0".join((c["texto"].strip(), c["imagem"], rodape())).encode()).hexdigest()


def registrar_teste(cid: int, mensagem_id: int):
    """mensagem_id: registro de whatsapp_mensagens já enviado."""
    with conexao() as con:
        con.execute("UPDATE campanhas SET testada = ?, teste_id = ? WHERE id = ?", (assinatura(campanha(cid)), mensagem_id, cid))


def teste_valido(c: dict) -> bool:
    if not c["teste_id"] or c["testada"] != assinatura(c):
        return False
    m = D.mensagem(c["teste_id"])
    return m["status"] == "enviada" and m["instancia"] == D.obter("instancia")


# ------------------------------------------------------------ público
def publico(c: dict) -> dict:
    """{"recebem": [{lead_id, empresa, numero, chave, texto}], "fora": {motivo: quantidade}, "sem_verificar": n}."""
    r, fora, vistos = [], {}, set()
    atuais, verificados, sem_verificar = P.atuais(), D.verificados(), 0
    usados = [x for x in campos_usados(c["texto"]) if x in CAMPOS]
    for lead in campanhas_dados.empresas(c["lista_id"]) if c["lista_id"] else []:
        numero = D.numero_verificavel(lead["telefone"])
        chave = P.chave(numero) if numero else ""
        permissao = atuais.get(chave, {}).get("situacao")
        falta = next((x for x in usados if not str(lead[x]).strip()), "")
        texto = montar(c["texto"], lead)
        motivo = ("Sem telefone" if not numero else "Não quer receber" if permissao == P.NAO_QUER else
                  "Sem autorização" if permissao != P.AUTORIZOU else "Sem WhatsApp" if verificados.get(numero) is False else
                  "Número repetido" if chave in vistos else f"Sem {falta}" if falta else
                  "Mensagem longa demais" if len(texto) > limite(c["imagem"]) else "")
        if motivo:
            fora[motivo] = fora.get(motivo, 0) + 1
            continue
        vistos.add(chave)
        sem_verificar += numero not in verificados
        r.append({"lead_id": lead["id"], "empresa": lead["nome"], "numero": numero, "chave": chave, "texto": texto})
    return {"recebem": r, "fora": fora, "sem_verificar": sem_verificar}


# ------------------------------------------------------------ disparo
def _hora(texto: str) -> time:
    return datetime.strptime(texto, "%H:%M").time()


def validar_disparo(c: dict):
    try:
        date.fromisoformat(c["inicio"])
    except ValueError:
        raise ValueError("Informe a data de início no formato dia/mês/ano.") from None
    try:
        inicio, fim = _hora(c["hora_inicio"]), _hora(c["hora_fim"])
    except ValueError:
        raise ValueError("Informe os horários no formato 09:00.") from None
    if inicio >= fim:
        raise ValueError("O horário final deve ser depois do inicial.")
    if not c["dias"]:
        raise ValueError("Escolha pelo menos um dia da semana.")
    if not 1 <= c["limite_dia"] <= MAX_DIA:
        raise ValueError(f"O limite por dia deve ficar entre 1 e {MAX_DIA}.")
    if not 1 <= c["intervalo_min"] <= MAX_INTERVALO:
        raise ValueError(f"O intervalo deve ficar entre 1 e {MAX_INTERVALO} minutos.")


def proximo_horario(c: dict, agora: datetime, ultimo: datetime = None, hoje: int = 0) -> datetime:
    """Quando a próxima mensagem pode sair. hoje: quantas já saíram no dia de agora."""
    abre, fecha = _hora(c["hora_inicio"]), _hora(c["hora_fim"])
    t = max(agora, datetime.combine(date.fromisoformat(c["inicio"]), abre))
    if ultimo:
        t = max(t, ultimo + timedelta(minutes=c["intervalo_min"]))
    if hoje >= c["limite_dia"] and t.date() == agora.date():
        t = datetime.combine(t.date() + timedelta(days=1), abre)
    while str(t.weekday()) not in c["dias"] or t.time() >= fecha:
        t = datetime.combine(t.date() + timedelta(days=1), abre)
    return max(t, datetime.combine(t.date(), abre))


def previsao(c: dict, quantidade: int, agora: datetime = None) -> tuple:
    """(primeiro envio, último envio) se nada interromper, ou None sem destinatários."""
    if not quantidade:
        return None
    ultimo, hoje = ritmo()
    t = primeiro = proximo_horario(c, agora or datetime.now(), ultimo, hoje)
    n = hoje + 1 if t.date() == (agora or datetime.now()).date() else 1
    for _ in range(quantidade - 1):
        seguinte = proximo_horario(c, t, t, n)
        n = n + 1 if seguinte.date() == t.date() else 1
        t = seguinte
    return primeiro, t


def ritmo() -> tuple:
    """(último envio, contando as boas-vindas do Copiloto; quantos de campanha hoje), somando todas as campanhas: o número é o mesmo."""
    r = _um("SELECT MAX(COALESCE(MAX(criada_em), ''), COALESCE((SELECT MAX(enviada_em) FROM boas_vindas), '')) AS ultimo, "
            "COALESCE(SUM(date(criada_em) = date('now', 'localtime')), 0) AS hoje "
            "FROM whatsapp_mensagens WHERE campanha_id IS NOT NULL")
    return datetime.strptime(r["ultimo"], FORMATO) if r["ultimo"] else None, r["hoje"]


def conferir_inicio(cid: int) -> dict:
    """Tudo o que pode ser conferido sem o servidor. Devolve o público de quem ainda não começou."""
    c = campanha(cid)
    outra = em_andamento()
    if outra:
        raise ValueError(f'A campanha "{outra["nome"]}" está em andamento. Espere terminar ou pause antes.')
    if c["situacao"] not in (RASCUNHO, PAUSADA):
        raise ValueError("Esta campanha já terminou. Duplique para enviar de novo.")
    if not D.configurado() or not D.ativo():
        raise ValueError("Configure e ative a integração na tela WhatsApp Connect.")
    validar_disparo(c)
    if c["situacao"] == RASCUNHO:
        if not c["lista_id"]:
            raise ValueError("Escolha a lista de empresas.")
        validar_mensagem(c)
    if not teste_valido(c):
        raise ValueError("Envie o teste desta mensagem para um número autorizado antes de iniciar.")
    if c["situacao"] == PAUSADA:
        return {}
    p = publico(c)
    if not p["recebem"]:
        raise ValueError("Nenhuma empresa desta lista pode receber. Registre a autorização de cada uma na aba Listas.")
    return p


def iniciar(cid: int):
    """Começa ou retoma. Só na primeira vez a fila é montada, com o texto de cada empresa."""
    p, c = conferir_inicio(cid), campanha(cid)
    with conexao() as con:
        if p:
            con.executemany("INSERT INTO campanha_destinatarios (campanha_id, lead_id, empresa, numero, chave, texto) "
                            "VALUES (:cid, :lead_id, :empresa, :numero, :chave, :texto)",
                            [{**d, "cid": cid} for d in p["recebem"]])
        con.execute("UPDATE campanhas SET situacao = 'andamento', motivo = '', saidas_vistas = ?, "
                    "iniciada_em = CASE iniciada_em WHEN '' THEN datetime('now', 'localtime') ELSE iniciada_em END WHERE id = ?",
                    (c["saidas"], cid))


def destinatarios(cid: int) -> list:
    return _todos("SELECT d.*, COALESCE(m.erro, '') AS erro, COALESCE(m.enviada_em, '') AS enviada_em FROM campanha_destinatarios d "
                  "LEFT JOIN whatsapp_mensagens m ON m.id = d.mensagem_id WHERE d.campanha_id = ? ORDER BY d.id", (cid,))


def registrar_proximo(cid: int) -> dict:
    """Mensagem registrada e pronta para sair, ou None se a fila acabou. A permissão é conferida de novo aqui."""
    c = campanha(cid)
    for d in _todos("SELECT * FROM campanha_destinatarios WHERE campanha_id = ? AND situacao = 'fila' ORDER BY id", (cid,)):
        motivo = "Lead excluído" if d["lead_id"] is None else ""
        if not motivo:
            permissao = P.atuais().get(d["chave"], {}).get("situacao")
            motivo = "" if permissao == P.AUTORIZOU else "Pediu para sair" if permissao == P.NAO_QUER else "Sem autorização"
        with conexao() as con:
            if motivo:
                con.execute("UPDATE campanha_destinatarios SET situacao = 'fora', motivo = ? WHERE id = ?", (motivo, d["id"]))
                continue
        m = D.registrar_envio(d["numero"], d["texto"], d["lead_id"], c["imagem"], cid)
        with conexao() as con:
            con.execute("UPDATE campanha_destinatarios SET situacao = 'enviando', mensagem_id = ? WHERE id = ?", (m["id"], d["id"]))
        return m
    return None


def excesso_de_saidas(c: dict) -> bool:
    return (c["enviadas"] >= SAIDAS_MINIMO and c["saidas"] > c["saidas_vistas"]
            and c["saidas"] / c["enviadas"] > SAIDAS_TAXA)


# ------------------------------------------------------------ respostas
def _limpar(texto: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", simplificar(texto)).split())


def respondeu_sim(texto: str) -> bool:
    """Só um SIM sem mais nada a interpretar. "Sim, quanto custa?" fica para a pessoa ler."""
    return _limpar(texto) in SIM


def pediu_para_sair(texto: str) -> bool:
    """Só o que não deixa dúvida. O resto aparece na aba Respostas para a pessoa decidir."""
    limpo = _limpar(texto)
    return limpo in SAIR or limpo.split()[:1] == ["sair"] or ("sair" in limpo.split() and len(limpo.split()) <= 3)


def _contatos() -> dict:
    """Quem recebeu mensagem nos últimos dias: {chave do número: data da primeira}."""
    r = {}
    limite_ = f"datetime('now', 'localtime', '-{DIAS_RESPOSTAS} days')"
    for m in conexao().execute("SELECT numero, MIN(criada_em) AS desde FROM whatsapp_mensagens WHERE "
                               f"(lead_id IS NOT NULL OR campanha_id IS NOT NULL) AND criada_em >= {limite_} GROUP BY numero "
                               f"UNION ALL SELECT numero, enviada_em FROM boas_vindas WHERE enviada_em >= {limite_}"):
        chave = P.chave(m["numero"])
        r[chave] = min(r.get(chave, m["desde"]), m["desde"])
    return r


def leitura_desde() -> datetime:
    """Início do período a ler, com 10 minutos de sobra, ou None se ninguém recebeu mensagem."""
    contatos = _contatos()
    if not contatos:
        return None
    inicio = min(contatos.values())
    lida = obter_config("respostas_lidas_ate")
    return datetime.strptime(max(inicio, lida) if lida else inicio, FORMATO) - timedelta(minutes=10)


def gravar_respostas(mensagens: list, ate: datetime) -> dict:
    """mensagens: saída de ClienteEvolution.recebidas. Só guarda as de quem recebeu mensagem do programa."""
    contatos, r = _contatos(), {"novas": 0, "sairam": 0, "sim": 0, "sem_numero": 0}
    lidas = {x["mensagem_id"] for x in _todos("SELECT mensagem_id FROM whatsapp_recebidas")}
    for m in sorted(mensagens, key=lambda m: m["em"]):
        em = m["em"].strftime(FORMATO)
        if not m["numero"]:
            r["sem_numero"] += 1
            continue
        try:
            chave = P.chave(m["numero"])
        except ErroEvolution:
            continue
        if m["id"] in lidas or chave not in contatos or m["em"] < datetime.strptime(contatos[chave], FORMATO) - timedelta(minutes=2):
            continue
        saiu = pediu_para_sair(m["texto"])
        if saiu:                    # o bloqueio entra antes: se algo falhar depois, ele já vale
            P.registrar([chave], P.NAO_QUER, "Resposta no WhatsApp", observacao=f"Respondeu: {m['texto'][:80]}")
        d = _um("SELECT id, campanha_id FROM campanha_destinatarios WHERE chave = ? AND situacao IN ('enviada', 'incerta', "
                "'enviando') ORDER BY id DESC LIMIT 1", (chave,))
        b = None if d else _um("SELECT id, texto, resposta FROM boas_vindas WHERE chave = ? AND enviada_em <> ''", (chave,))
        sim = bool(b) and respondeu_sim(m["texto"]) and re.search(r"\bSIM\b", b["texto"]) is not None and chave not in P.atuais()
        if sim:                     # a mensagem pediu SIM para continuar: a resposta é a autorização
            P.registrar([chave], P.AUTORIZOU, "Resposta no WhatsApp", min(em[:10], date.today().isoformat()),
                        f"Respondeu às boas-vindas: {m['texto'][:80]}")
        with conexao() as con:
            con.execute("INSERT INTO whatsapp_recebidas (mensagem_id, numero, campanha_id, boas_vinda_id, texto, saiu, recebida_em) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", (m["id"], chave, d and d["campanha_id"], b and b["id"], m["texto"][:1000], int(saiu), em))
            if b and b["resposta"] != "saiu":
                con.execute("UPDATE boas_vindas SET resposta = ? WHERE id = ?",
                            ("saiu" if saiu else "sim" if sim else b["resposta"] or "respondeu", b["id"]))
            if d:
                con.execute("UPDATE campanha_destinatarios SET resposta = CASE WHEN ? OR resposta = 'saiu' THEN 'saiu' "
                            "ELSE 'respondeu' END WHERE id = ?", (saiu, d["id"]))
        lidas.add(m["id"])
        r["novas"] += 1
        r["sairam"] += saiu
        r["sim"] += sim
    salvar_config("respostas_lidas_ate", ate.strftime(FORMATO))
    return r


def respostas() -> list:
    """Respostas guardadas, da mais nova para a mais antiga, com empresa, campanha e situação atual do número."""
    nomes = {}
    for r in conexao().execute("SELECT nome, telefone FROM leads WHERE telefone <> '' ORDER BY id DESC"):
        numero = D.numero_verificavel(r["telefone"])
        if numero:
            nomes[P.chave(numero)] = r["nome"]
    atuais = P.atuais()
    return [{**r, "empresa": nomes.get(r["numero"], ""), "situacao": atuais.get(r["numero"], {}).get("situacao", P.CONTATADO)}
            for r in _todos("SELECT r.*, COALESCE(c.nome, CASE WHEN r.boas_vinda_id IS NOT NULL THEN 'Boas-vindas' ELSE '' END) AS campanha FROM whatsapp_recebidas r "
                            "LEFT JOIN campanhas c ON c.id = r.campanha_id ORDER BY r.recebida_em DESC, r.id DESC LIMIT 1000")]


def acompanhar() -> bool:
    """Há campanha ou boas-vindas com envio recente, então vale consultar as respostas sozinho."""
    return _um("SELECT EXISTS (SELECT 1 FROM whatsapp_mensagens WHERE campanha_id IS NOT NULL AND "
               "criada_em >= datetime('now', 'localtime', '-7 days')) OR EXISTS (SELECT 1 FROM boas_vindas WHERE "
               "enviada_em >= datetime('now', 'localtime', '-7 days')) AS ha")["ha"] == 1


# ------------------------------------------------------------ backup
def enviados() -> list:
    """Quem já recebeu cada campanha, para uma cópia antiga do banco não fazer a fila repetir envios."""
    return _todos("SELECT c.criada_em, c.nome, d.chave, d.situacao, d.motivo FROM campanha_destinatarios d "
                  "JOIN campanhas c ON c.id = d.campanha_id WHERE d.situacao NOT IN ('fila', 'fora')")


def manter_enviados(lista: list):
    with conexao() as con:
        con.executemany("UPDATE campanha_destinatarios SET situacao = CASE :situacao WHEN 'enviando' THEN 'incerta' ELSE :situacao END, "
                        "motivo = 'Já enviada antes de importar o backup' WHERE situacao = 'fila' AND chave = :chave AND campanha_id IN "
                        "(SELECT id FROM campanhas WHERE criada_em = :criada_em AND nome = :nome)", lista)
