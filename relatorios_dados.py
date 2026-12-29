"""Cálculos dos relatórios (SQLite, somente leitura). Use somente na thread principal.

Cada relatório devolve um Resultado, com os números sem formatação: a tela, o PDF e as planilhas usam os mesmos dados.
Valores em centavos, percentuais de 0 a 100. None quer dizer que não há como calcular, e não zero.
"""
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import acesso
import catalogo_dados
import clientes_dados
import funil_dados as F
import vendas_dados
from database import conexao

TEXTO, INTEIRO, REAIS, PERCENTUAL, DIAS, DATA = "texto", "inteiro", "reais", "percentual", "dias", "data"
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
PERSONALIZADO, TUDO = "Personalizado", "Todo o período"
PERIODOS = ("Este mês", "Mês passado", "Últimos 7 dias", "Últimos 30 dias", "Últimos 90 dias", "Este ano", TUDO, PERSONALIZADO)
A_VENCER = ("Próximos 30 dias", "Próximos 90 dias", "Este mês inteiro", "Mês passado", "Este ano inteiro", TUDO, PERSONALIZADO)
VAZIO = "Não informado"


class ErroRelatorio(ValueError):
    pass


@dataclass
class Coluna:
    chave: str
    titulo: str
    tipo: str = INTEIRO
    largura: int = 90
    ocultavel: bool = False         # some da tela quando falta largura; nos arquivos aparece sempre


@dataclass
class Resultado:
    cards: list                     # (título, ícone, valor, tipo, observação)
    colunas: list
    linhas: list                    # dicionários com as chaves das colunas
    total: dict = None              # linha de total, ou None
    grafico: str = ""               # título do gráfico
    barras: list = field(default_factory=list)      # (nome, número, texto)
    nota: str = ""                  # como o número é contado


@dataclass
class Relatorio:
    chave: str
    grupo: str
    nome: str
    descricao: str
    gerar: object                   # (início, fim, agrupar) -> Resultado
    agrupar: tuple = ()
    periodos: tuple = PERIODOS      # vazio: situação de hoje
    permissao: str = ""             # a mesma da tela de onde vêm os dados


# ------------------------------------------------------------ período
def periodo(nome: str, hoje: date = None) -> tuple:
    """(início, fim), com os dois dias incluídos. Todo o período: (None, None)."""
    hoje = hoje or date.today()
    primeiro = hoje.replace(day=1)
    if nome == TUDO:
        return None, None
    if nome == "Este mês":
        return primeiro, hoje
    if nome == "Mês passado":
        fim = primeiro - timedelta(days=1)
        return fim.replace(day=1), fim
    if nome == "Este ano":
        return hoje.replace(month=1, day=1), hoje
    if nome == "Este mês inteiro":
        return primeiro, hoje.replace(day=monthrange(hoje.year, hoje.month)[1])
    if nome == "Este ano inteiro":
        return hoje.replace(month=1, day=1), hoje.replace(month=12, day=31)
    if nome in ("Próximos 30 dias", "Próximos 90 dias"):
        return hoje, hoje + timedelta(days=int(nome.split()[1]) - 1)
    dias = {"Últimos 7 dias": 7, "Últimos 30 dias": 30, "Últimos 90 dias": 90}[nome]
    return hoje - timedelta(days=dias - 1), hoje


def ler_periodo(inicio: str, fim: str) -> tuple:
    """Datas digitadas em dd/mm/aaaa."""
    try:
        de, ate = (date.fromisoformat(F.ler_data(t)) for t in (inicio, fim))
    except ValueError as exc:
        raise ErroRelatorio(str(exc)) from None
    if de > ate:
        raise ErroRelatorio("A data inicial é depois da data final.")
    return de, ate


def texto_periodo(de, ate) -> str:
    return f"{de:%d/%m/%Y} a {ate:%d/%m/%Y}" if de else TUDO


def anterior(de, ate) -> tuple:
    """Período de comparação: do mesmo tamanho, logo antes. Mês inteiro ou em curso compara com o mês anterior."""
    if de.day == 1 and (de.year, de.month) == (ate.year, ate.month):
        fim_mes = de - timedelta(days=1)
        inteiro = ate.day == monthrange(ate.year, ate.month)[1]
        return fim_mes.replace(day=1), fim_mes if inteiro else fim_mes.replace(day=min(ate.day, fim_mes.day))
    return de - (ate - de) - timedelta(days=1), de - timedelta(days=1)


def _entre(campo, de, ate) -> tuple:
    """(condição, valores) para uma data ou data e hora em texto."""
    if de is None:
        return f"{campo} <> ''", ()
    return f"substr({campo}, 1, 10) BETWEEN ? AND ?", (de.isoformat(), ate.isoformat())


def _todos(sql, args=()) -> list:
    return [dict(r) for r in conexao().execute(sql, args)]


def _um(sql, args=()):
    return conexao().execute(sql, args).fetchone()[0]


def _comparado(contar, de, ate) -> str:
    """Observação com o total do período anterior. contar(condição de datas) devolve o número."""
    return "" if de is None else f"Período anterior: {mostrar(contar(*anterior(de, ate)), INTEIRO)}"


# ------------------------------------------------------------ formatos
def parte(n, total):
    return 100 * n / total if total else None


def mostrar(valor, tipo: str) -> str:
    if valor is None:
        return "–" if tipo != TEXTO else ""
    if tipo == INTEIRO:
        return f"{valor:,}".replace(",", ".")
    if tipo == REAIS:
        return ("-" if valor < 0 else "") + catalogo_dados.reais(abs(valor))
    if tipo == PERCENTUAL:
        return f"{valor:.1f}".replace(".", ",").removesuffix(",0") + "%"
    if tipo == DIAS:
        texto = f"{valor:.1f}".replace(".", ",").removesuffix(",0")
        return f"{texto} dia" if texto in ("0", "1") else f"{texto} dias"
    if tipo == DATA:
        return F.mostrar_data(valor[:10])
    return str(valor)


def _mes(iso: str) -> str:
    return f"{MESES[int(iso[5:7]) - 1]}/{iso[:4]}"


def _somar(linhas, chaves) -> dict:
    return {c: sum(l[c] or 0 for l in linhas) for c in chaves}


def _barras(linhas, nome, campo, tipo=INTEIRO, maximo=8) -> list:
    return [(l[nome], l[campo], mostrar(l[campo], tipo)) for l in linhas if l[campo]][:maximo]


def _agrupar(registros, agrupar, chaves) -> list:
    """[(rótulo, registros)] do maior para o menor; por mês, em ordem de data."""
    grupos = defaultdict(list)
    for r in registros:
        grupos[chaves[agrupar](r) or VAZIO].append(r)
    if agrupar == "Mês":
        return [(_mes(k), v) for k, v in sorted(grupos.items())]
    return sorted(grupos.items(), key=lambda g: (g[0] == VAZIO, -len(g[1]), g[0].casefold()))


# ------------------------------------------------------------ captar
def leads_captados(de, ate, agrupar) -> Resultado:
    onde, args = _entre("l.criado_em", de, ate)
    rs = _todos(f"""SELECT l.*, EXISTS (SELECT 1 FROM oportunidades o WHERE o.lead_id = l.id) AS funil,
                    EXISTS (SELECT 1 FROM clientes c WHERE c.lead_id = l.id) AS cliente FROM leads l WHERE {onde}""", args)
    linhas = []
    for nome, g in _agrupar(rs, agrupar, {"Cidade": lambda r: " - ".join(v for v in (r["cidade"], r["uf"]) if v), "Categoria": lambda r: r["categoria"],
                                         "Mês": lambda r: r["criado_em"][:7]}):
        linhas.append({"nome": nome, "leads": len(g), "telefone": sum(bool(r["telefone"]) for r in g), "email": sum(bool(r["email"]) for r in g),
                       "sem_site": sum(not r["site"] for r in g), "funil": sum(r["funil"] for r in g), "clientes": sum(r["cliente"] for r in g)})
    t = _somar(linhas, ("leads", "telefone", "email", "sem_site", "funil", "clientes"))

    def contar(*p):
        c, a = _entre("criado_em", *p)
        return _um(f"SELECT COUNT(*) FROM leads WHERE {c}", a)

    def fatia(n):
        return f"{mostrar(parte(n, t['leads']), PERCENTUAL)} dos leads" if t["leads"] else ""
    return Resultado(
        [("Leads captados", "fornecedores", t["leads"], INTEIRO, _comparado(contar, de, ate)),
         ("Com telefone", "telefone", t["telefone"], INTEIRO, fatia(t["telefone"])), ("Sem site", "site", t["sem_site"], INTEIRO, fatia(t["sem_site"])),
         ("Foram para o funil", "funil", t["funil"], INTEIRO, fatia(t["funil"]))],
        [Coluna("nome", agrupar, TEXTO, 210), Coluna("leads", "Leads"), Coluna("telefone", "Com telefone", INTEIRO, 105), Coluna("email", "Com e-mail", INTEIRO, 90, True),
         Coluna("sem_site", "Sem site"), Coluna("funil", "No funil"), Coluna("clientes", "Clientes")],
        linhas, t, f"Leads por {agrupar.lower()}", _barras(linhas, "nome", "leads"),
        "Cada empresa conta uma vez, no dia em que foi encontrada pela primeira vez.")


def buscas_realizadas(de, ate, agrupar) -> Resultado:
    onde, args = _entre("criada_em", de, ate)
    rs = _todos(f"SELECT * FROM buscas WHERE {onde}", args)
    linhas = []
    for nome, g in _agrupar(rs, agrupar, {"Cidade": lambda r: f"{r['cidade']} - {r['uf']}", "Tipo ou nome": lambda r: r["tipo"],
                                         "Mês": lambda r: r["criada_em"][:7]}):
        s = _somar(g, ("encontrados", "novos"))
        linhas.append({"nome": nome, "buscas": len(g), **s, "aproveitamento": parte(s["novos"], s["encontrados"]),
                       "ultima": max(r["criada_em"] for r in g)})
    t = _somar(linhas, ("buscas", "encontrados", "novos"))
    t["aproveitamento"] = parte(t["novos"], t["encontrados"])

    def contar(*p):
        c, a = _entre("criada_em", *p)
        return _um(f"SELECT COUNT(*) FROM buscas WHERE {c}", a)
    return Resultado(
        [("Buscas", "buscar", t["buscas"], INTEIRO, _comparado(contar, de, ate)), ("Empresas encontradas", "fornecedores", t["encontrados"], INTEIRO, ""),
         ("Leads novos", "novo", t["novos"], INTEIRO, ""), ("Aproveitamento", "relatorios", t["aproveitamento"], PERCENTUAL, "das encontradas")],
        [Coluna("nome", agrupar, TEXTO, 210), Coluna("buscas", "Buscas"), Coluna("encontrados", "Encontradas"), Coluna("novos", "Leads novos"),
         Coluna("aproveitamento", "Aproveitamento", PERCENTUAL, 120), Coluna("ultima", "Última busca", DATA, 110)],
        linhas, t, f"Leads novos por {agrupar.lower()}", _barras(sorted(linhas, key=lambda l: -l["novos"]) if agrupar != "Mês" else linhas, "nome", "novos"),
        "Aproveitamento: quantas das empresas encontradas ainda não estavam nos seus leads. Buscas apagadas do Histórico não entram.")


# ------------------------------------------------------------ vender
def _tempos(o, eventos, ordem) -> tuple:
    """(posição da etapa mais avançada, {etapa: dias}). Só contam as etapas de que a empresa já saiu."""
    etapa, desde, mais, tempos = "a_contatar", o["criada_em"], ordem.index(o["etapa"]), defaultdict(float)

    def dias(ate):
        if len(ate) == 10:              # o encerramento guarda só o dia
            return max(0, (date.fromisoformat(ate) - date.fromisoformat(desde[:10])).days)
        return max(0.0, (datetime.fromisoformat(ate) - datetime.fromisoformat(desde)).total_seconds() / 86400)
    for e in eventos:
        if e["para"] in ordem and e["de"]:
            tempos[etapa] += dias(e["criado_em"])
            etapa, desde = e["para"], e["criado_em"]
            mais = max(mais, ordem.index(etapa))
    if o["desfecho"]:
        tempos[etapa] += dias(o["encerrada_em"])
    return mais, tempos


def funil_conversao(de, ate, _=None) -> Resultado:
    onde, args = _entre("criada_em", de, ate)
    rs, eventos = _todos(f"SELECT * FROM oportunidades WHERE {onde}", args), defaultdict(list)
    for e in _todos("SELECT * FROM oportunidade_eventos WHERE para <> '' ORDER BY id"):
        eventos[e["oportunidade_id"]].append(e)
    ordem, chegaram, tempos = list(F.ETAPAS), [0] * (len(F.ETAPAS) + 1), defaultdict(list)
    for o in rs:
        mais, t = _tempos(o, eventos[o["id"]], ordem)
        if o["desfecho"] == F.GANHO:
            mais = len(ordem)
        for i in range(mais + 1):
            chegaram[i] += 1
        for etapa, dias in t.items():
            tempos[etapa].append(dias)
    abertas = [o for o in rs if not o["desfecho"]]
    linhas = []
    for i, (etapa, nome) in enumerate([*F.ETAPAS.items(), (F.GANHO, "Venda fechada")]):
        agora = [o for o in abertas if o["etapa"] == etapa]
        venda = etapa == F.GANHO
        linhas.append({"nome": nome, "chegaram": chegaram[i], "seguiram": parte(chegaram[i], chegaram[i - 1]) if i else None,
                       "agora": None if venda else len(agora), "valor": None if venda else sum(o["valor"] or 0 for o in agora),
                       "tempo": sum(tempos[etapa]) / len(tempos[etapa]) if tempos[etapa] else None})
    vendas = [o for o in rs if o["desfecho"] == F.GANHO]
    perdidas = sum(o["desfecho"] == F.PERDIDO for o in rs)
    atrasadas = sum(F.atraso(o) > 0 for o in abertas)

    def contar(*p):
        c, a = _entre("criada_em", *p)
        return _um(f"SELECT COUNT(*) FROM oportunidades WHERE {c}", a)
    return Resultado(
        [("Entraram no funil", "funil", len(rs), INTEIRO, _comparado(contar, de, ate)),
         ("Viraram venda", "ok", len(vendas), INTEIRO, f"{mostrar(parte(len(vendas), len(rs)), PERCENTUAL)} das que entraram" if rs else ""),
         ("Perdidas", "fechar", perdidas, INTEIRO, f"{mostrar(parte(perdidas, len(rs)), PERCENTUAL)} das que entraram" if rs else ""),
         ("Em aberto", "prazos", len(abertas), INTEIRO, f"{atrasadas} com ação atrasada" if atrasadas else "")],
        [Coluna("nome", "Etapa", TEXTO, 200), Coluna("chegaram", "Chegaram", INTEIRO, 110), Coluna("seguiram", "Seguiram", PERCENTUAL, 110),
         Coluna("agora", "Estão agora", INTEIRO, 110), Coluna("valor", "Valor em aberto", REAIS, 140), Coluna("tempo", "Tempo médio", DIAS, 120)],
        linhas, None, "Quantas empresas chegaram a cada etapa",
        [(l["nome"], l["chegaram"], mostrar(l["chegaram"], INTEIRO) + (f" · {mostrar(l['seguiram'], PERCENTUAL)}" if l["seguiram"] is not None else ""))
         for l in linhas] if rs else [],
        "Empresas que entraram no funil no período. Seguiram: parte das que chegaram à etapa anterior. Quem pulou uma etapa conta como se tivesse passado por ela.")


def negociacoes_encerradas(de, ate, agrupar) -> Resultado:
    onde, args = _entre("o.encerrada_em", de, ate)
    rs = _todos(f"SELECT o.*, l.cidade, l.uf FROM oportunidades o JOIN leads l ON l.id = o.lead_id WHERE o.desfecho <> '' AND {onde}", args)
    ganhas = [o for o in rs if o["desfecho"] == F.GANHO]
    valor, perdidas = sum(o["valor"] or 0 for o in ganhas), len(rs) - len(ganhas)
    por_motivo = agrupar == "Motivo da perda"
    base = [o for o in rs if o["desfecho"] == F.PERDIDO] if por_motivo else rs
    linhas = []
    for nome, g in _agrupar(base, agrupar, {"Serviço": lambda r: r["servico"], "Cidade": lambda r: " - ".join(v for v in (r["cidade"], r["uf"]) if v),
                                           "Mês": lambda r: r["encerrada_em"][:7], "Motivo da perda": lambda r: r["motivo"]}):
        venda = [o["valor"] or 0 for o in g if o["desfecho"] == F.GANHO]
        linhas.append({"nome": nome, "encerradas": len(g), "ganhas": len(venda), "perdidas": len(g) - len(venda), "taxa": parte(len(venda), len(g)),
                       "valor": sum(venda), "media": sum(venda) // len(venda) if venda else None, "fatia": parte(len(g), len(base)),
                       "proposta": sum(o["etapa"] == "proposta" for o in g)})
    cards = [("Valor fechado", "moedas", valor, REAIS, ""), ("Vendas", "ok", len(ganhas), INTEIRO, ""),
             ("Taxa de ganho", "relatorios", parte(len(ganhas), len(rs)), PERCENTUAL, f"de {mostrar(len(rs), INTEIRO)} encerradas"),
             ("Valor médio", "dolar", valor // len(ganhas) if ganhas else None, REAIS, "por venda")]
    if de:
        c, a = _entre("encerrada_em", *anterior(de, ate))
        cards[0] = (*cards[0][:4], "Anterior: " + mostrar(_um(f"SELECT COALESCE(SUM(valor), 0) FROM oportunidades WHERE desfecho = 'ganho' AND {c}", a), REAIS))
    nota = "Negociações do Funil, pela data do encerramento. Os pedidos de venda estão no relatório Vendas."
    if por_motivo:
        return Resultado(cards, [Coluna("nome", agrupar, TEXTO, 260), Coluna("perdidas", "Perdidas"), Coluna("fatia", "Parte das perdas", PERCENTUAL, 140),
                                 Coluna("proposta", "Já tinham proposta", INTEIRO, 150)], linhas,
                         {"perdidas": perdidas, "fatia": parte(perdidas, perdidas), "proposta": sum(l["proposta"] for l in linhas)},
                         "Motivos de perda", _barras(linhas, "nome", "perdidas"), nota)
    por_valor = linhas if agrupar == "Mês" else sorted(linhas, key=lambda l: -l["valor"])
    return Resultado(cards, [Coluna("nome", agrupar, TEXTO, 210), Coluna("encerradas", "Encerradas"), Coluna("ganhas", "Ganhas"), Coluna("perdidas", "Perdidas"),
                             Coluna("taxa", "Taxa de ganho", PERCENTUAL, 120), Coluna("valor", "Valor fechado", REAIS, 130),
                             Coluna("media", "Valor médio", REAIS, 115, True)], linhas,
                     {"encerradas": len(rs), "ganhas": len(ganhas), "perdidas": perdidas, "taxa": parte(len(ganhas), len(rs)), "valor": valor,
                      "media": valor // len(ganhas) if ganhas else None},
                     f"Valor fechado por {agrupar.lower()}", _barras(por_valor, "nome", "valor", REAIS), nota)


def clientes_cadastrados(de, ate, agrupar) -> Resultado:
    onde, args = _entre("criado_em", de, ate)
    rs = _todos(f"SELECT * FROM clientes WHERE {onde}", args)
    linhas = []
    for nome, g in _agrupar(rs, agrupar, {"Origem": lambda r: r["origem"], "Cidade": lambda r: " - ".join(v for v in (r["municipio"], r["uf"]) if v),
                                         "Atividade": lambda r: r["atividade"], "Tipo": lambda r: clientes_dados.TIPOS[r["tipo"]],
                                         "Mês": lambda r: r["criado_em"][:7]}):
        linhas.append({"nome": nome, "clientes": len(g), "fatia": parte(len(g), len(rs)), "ativos": sum(r["ativo"] for r in g),
                       "inativos": sum(not r["ativo"] for r in g), "empresas": sum(r["tipo"] == clientes_dados.JURIDICA for r in g),
                       "sem_documento": sum(not r["documento"] for r in g)})
    t = _somar(linhas, ("clientes", "ativos", "inativos", "empresas", "sem_documento"))
    t["fatia"] = parte(len(rs), len(rs))

    def contar(*p):
        c, a = _entre("criado_em", *p)
        return _um(f"SELECT COUNT(*) FROM clientes WHERE {c}", a)
    return Resultado(
        [("Clientes cadastrados", "clientes", len(rs), INTEIRO, _comparado(contar, de, ate)), ("Ativos", "ok", t["ativos"], INTEIRO, ""),
         ("Pessoa jurídica", "servicos", t["empresas"], INTEIRO, ""), ("Sem CPF ou CNPJ", "alerta", t["sem_documento"], INTEIRO, "para completar" if t["sem_documento"] else "")],
        [Coluna("nome", agrupar, TEXTO, 210), Coluna("clientes", "Clientes"), Coluna("fatia", "Parte do total", PERCENTUAL, 120), Coluna("ativos", "Ativos"),
         Coluna("inativos", "Inativos", INTEIRO, 90, True), Coluna("empresas", "Pessoa jurídica", INTEIRO, 120), Coluna("sem_documento", "Sem CPF ou CNPJ", INTEIRO, 130)],
        linhas, t, f"Clientes por {agrupar.lower()}", _barras(linhas, "nome", "clientes"), "Pela data em que o cliente foi cadastrado.")


# ------------------------------------------------------------ pedidos de venda
def _pedidos(de, ate) -> list:
    """Pedidos vendidos que o usuário pode ver, pela data da confirmação."""
    onde, args = _entre("p.confirmado_em", de, ate)
    regra, valores = vendas_dados.visiveis()
    return _todos(f"""SELECT p.*, c.nome AS cliente, c.municipio, c.uf, COALESCE(u.nome, '') AS vendedor FROM pedidos p JOIN clientes c ON c.id = p.cliente_id
                      LEFT JOIN usuarios u ON u.id = p.vendedor_id WHERE p.situacao IN ('confirmado', 'andamento', 'concluido') AND {onde} AND {regra}
                      ORDER BY p.id""", (*args, *valores))


def _resumir_pedidos(g) -> dict:
    """A margem usa só os pedidos com custo completo, sobre o valor sem frete nem outras despesas."""
    com_custo = [p for p in g if p["custo"] is not None]
    receita = sum(p["total"] - p["frete"] - p["outras"] for p in com_custo)
    lucro = receita - sum(p["custo"] for p in com_custo)
    valor = sum(p["total"] for p in g)
    return {"pedidos": len(g), "valor": valor, "media": valor // len(g) if g else None, "lucro": lucro if com_custo else None, "margem": parte(lucro, receita)}


def vendas(de, ate, agrupar) -> Resultado:
    ps, com_custo = _pedidos(de, ate), acesso.pode("valores.custo")
    linhas = [{"nome": nome, **_resumir_pedidos(g)} for nome, g in _agrupar(ps, agrupar, {
        "Mês": lambda p: p["confirmado_em"][:7], "Cliente": lambda p: p["cliente"], "Vendedor": lambda p: p["vendedor"],
        "Cidade": lambda p: " - ".join(v for v in (p["municipio"], p["uf"]) if v)})]
    t = _resumir_pedidos(ps)
    for l in linhas:
        l["fatia"] = parte(l["valor"], t["valor"])
    if agrupar != "Mês":
        linhas.sort(key=lambda l: -l["valor"])
    t["fatia"] = parte(t["valor"], t["valor"])
    clientes = len({p["cliente_id"] for p in ps})
    sem_custo = sum(p["custo"] is None for p in ps)
    ultimo = ("Margem", "relatorios", t["margem"], PERCENTUAL, f"sem {sem_custo} de {len(ps)} pedidos" if sem_custo else "") if com_custo else (
        "Clientes", "clientes", clientes, INTEIRO, "")
    colunas = [Coluna("nome", agrupar, TEXTO, 200), Coluna("pedidos", "Pedidos", INTEIRO, 80), Coluna("valor", "Valor vendido", REAIS, 125),
               Coluna("fatia", "Parte do total", PERCENTUAL, 110), Coluna("media", "Valor médio", REAIS, 115, True)]
    if com_custo:
        colunas += [Coluna("lucro", "Lucro bruto", REAIS, 115), Coluna("margem", "Margem", PERCENTUAL, 80)]
    return Resultado(
        [("Valor vendido", "moedas", t["valor"], REAIS, "" if de is None else "Anterior: " + mostrar(sum(p["total"] for p in _pedidos(*anterior(de, ate))), REAIS)),
         ("Pedidos", "vendas", len(ps), INTEIRO, "de " + (f"{clientes} clientes" if clientes != 1 else "1 cliente") if ps else ""),
         ("Valor médio", "dolar", t["media"], REAIS, "por pedido"), ultimo],
        colunas, linhas, t, f"Valor vendido por {agrupar.lower()}", _barras(linhas, "nome", "valor", REAIS),
        "Pedidos confirmados, em andamento e concluídos, pela data da confirmação, com frete e outras despesas."
        + (" Lucro e margem não incluem frete nem os pedidos sem custo completo." if com_custo else ""))


def itens_vendidos(de, ate, agrupar) -> Resultado:
    ps = {p["id"]: p for p in _pedidos(de, ate)}
    itens = [i for i in _todos("""SELECT i.*, COALESCE(p.categoria, s.categoria, '') AS categoria FROM pedido_itens i LEFT JOIN produtos p ON p.id = i.produto_id
                                  LEFT JOIN servicos s ON s.id = i.servico_id""") if i["pedido_id"] in ps]
    linhas = []
    total = sum(i["total"] for i in itens)
    for nome, g in _agrupar(itens, agrupar, {"Item": lambda i: i["descricao"], "Categoria": lambda i: i["categoria"],
                                            "Tipo": lambda i: vendas_dados.TIPOS[i["tipo"]]}):
        unidades = {i["unidade"] for i in g}            # unidades diferentes não se somam
        unidade = "" if unidades == {"Unidade"} else next(iter(unidades))
        linhas.append({"nome": nome, "pedidos": len({i["pedido_id"] for i in g}), "valor": sum(i["total"] for i in g), "fatia": parte(sum(i["total"] for i in g), total),
                       "desconto": sum(i["desconto"] for i in g),
                       "quantidade": f"{catalogo_dados.quantidade(sum(i['quantidade'] for i in g))} {unidade}".strip() if len(unidades) == 1 else ""})
    linhas.sort(key=lambda l: -l["valor"])
    por_tipo = {t: sum(i["total"] for i in itens if i["tipo"] == t) for t in vendas_dados.TIPOS}
    return Resultado(
        [("Valor dos itens", "moedas", total, REAIS, ""), *((nome, icone, por_tipo[t], REAIS, f"{mostrar(parte(por_tipo[t], total), PERCENTUAL)} do valor" if total else "")
         for nome, icone, t in (("Produtos vendidos", "produtos", vendas_dados.PRODUTO), ("Locações", "prazos", vendas_dados.LOCACAO), ("Serviços", "servicos", vendas_dados.SERVICO)))],
        [Coluna("nome", agrupar, TEXTO, 230), Coluna("quantidade", "Quantidade", TEXTO, 120), Coluna("pedidos", "Pedidos", INTEIRO, 80),
         Coluna("desconto", "Desconto", REAIS, 110, True), Coluna("valor", "Valor", REAIS, 125), Coluna("fatia", "Parte do total", PERCENTUAL, 110)],
        linhas, {"pedidos": len({i["pedido_id"] for i in itens}), "desconto": sum(i["desconto"] for i in itens), "valor": total, "fatia": parte(total, total)},
        f"Valor por {agrupar.lower()}", _barras(linhas, "nome", "valor", REAIS),
        "Itens dos pedidos vendidos. O valor já tem o desconto do item, mas não o desconto geral do pedido nem o frete, por isso pode diferir do relatório Vendas.")


def recebimentos(de, ate, agrupar) -> Resultado:
    ps = [p for p in vendas_dados.parcelas() if de is None or de.isoformat() <= p["vencimento"] <= ate.isoformat()]

    def resumir(g):
        recebido, vencido = sum(p["valor"] for p in g if p["recebida_em"]), sum(p["valor"] for p in g if p["atrasada"])
        valor = sum(p["valor"] for p in g)
        return {"parcelas": len(g), "valor": valor, "recebido": recebido, "vencido": vencido, "a_vencer": valor - recebido - vencido}
    linhas = [{"nome": nome, **resumir(g)} for nome, g in _agrupar(ps, agrupar, {
        "Mês": lambda p: p["vencimento"][:7], "Cliente": lambda p: p["cliente"], "Forma de pagamento": lambda p: p["forma"], "Vendedor": lambda p: p["vendedor"]})]
    if agrupar != "Mês":
        linhas.sort(key=lambda l: -l["valor"])
    t, atrasadas = resumir(ps), sum(p["atrasada"] for p in ps)
    return Resultado(
        [("Total das parcelas", "moedas", t["valor"], REAIS, f"{len(ps)} parcelas" if len(ps) != 1 else "1 parcela"), ("Recebido", "ok", t["recebido"], REAIS, ""),
         ("A vencer", "prazos", t["a_vencer"], REAIS, ""),
         ("Vencido", "alerta", t["vencido"], REAIS, (f"{atrasadas} parcelas" if atrasadas != 1 else "1 parcela") if atrasadas else "")],
        [Coluna("nome", agrupar, TEXTO, 220), Coluna("parcelas", "Parcelas", INTEIRO, 80), Coluna("valor", "Total", REAIS, 120), Coluna("recebido", "Recebido", REAIS, 120),
         Coluna("a_vencer", "A vencer", REAIS, 120), Coluna("vencido", "Vencido", REAIS, 120)],
        linhas, t, f"Parcelas por {agrupar.lower()}", _barras(linhas, "nome", "valor", REAIS), "Parcelas dos pedidos vendidos, pela data de vencimento.")


# ------------------------------------------------------------ divulgar
def campanhas(de, ate, _=None) -> Resultado:
    linhas = []
    envios = (("campanha_destinatarios", "c.nome", "m.enviada_em", "JOIN campanhas c ON c.id = d.campanha_id JOIN whatsapp_mensagens m ON m.id = d.mensagem_id", "c.id"),
              ("boas_vindas", "CASE d.tarefa WHEN '' THEN 'Copiloto IA' ELSE d.tarefa END", "d.enviada_em", "", "d.tarefa_id, d.tarefa"))
    for tabela, nome, quando, junta, grupo in envios:
        onde, args = _entre(quando, de, ate)
        for r in _todos(f"""SELECT {nome} AS nome, COUNT(*) AS enviadas, SUM(d.resposta <> '') AS respostas, SUM(d.resposta = 'saiu') AS saidas,
                            MIN({quando}) AS inicio, MAX({quando}) AS fim FROM {tabela} d {junta}
                            WHERE d.situacao = 'enviada' AND {onde} GROUP BY {grupo}""", args):
            linhas.append({**r, "tipo": "Campanha" if tabela == "campanha_destinatarios" else "Boas-vindas"})
    linhas.sort(key=lambda l: l["inicio"], reverse=True)
    for l in linhas:
        l["taxa"] = parte(l["respostas"], l["enviadas"])
    t = _somar(linhas, ("enviadas", "respostas", "saidas"))
    t["taxa"] = parte(t["respostas"], t["enviadas"])

    def contar(*p):
        n = 0
        for tabela, _, quando, junta, _ in envios:
            c, a = _entre(quando, *p)
            n += _um(f"SELECT COUNT(*) FROM {tabela} d {junta} WHERE d.situacao = 'enviada' AND {c}", a)
        return n
    return Resultado(
        [("Mensagens enviadas", "campanhas", t["enviadas"], INTEIRO, _comparado(contar, de, ate)), ("Responderam", "whatsapp", t["respostas"], INTEIRO, ""),
         ("Taxa de resposta", "relatorios", t["taxa"], PERCENTUAL, "das enviadas"),
         ("Pediram para sair", "fechar", t["saidas"], INTEIRO, f"{mostrar(parte(t['saidas'], t['enviadas']), PERCENTUAL)} das enviadas" if t["enviadas"] else "")],
        [Coluna("nome", "Campanha", TEXTO, 200), Coluna("tipo", "Tipo", TEXTO, 105, True), Coluna("inicio", "Primeiro envio", DATA, 105, True),
         Coluna("fim", "Último envio", DATA, 105), Coluna("enviadas", "Enviadas", INTEIRO, 80), Coluna("respostas", "Respostas", INTEIRO, 85),
         Coluna("taxa", "Taxa de resposta", PERCENTUAL, 125), Coluna("saidas", "Saíram", INTEIRO, 70)],
        linhas, t, "Taxa de resposta", [(l["nome"], l["taxa"], mostrar(l["taxa"], PERCENTUAL)) for l in
                                        sorted(linhas, key=lambda l: -l["taxa"])[:8]],
        "Campanhas e boas-vindas do Copiloto IA, pela data do envio. Mensagens de teste e com falha não entram.")


# ------------------------------------------------------------ catálogo
def catalogo(_de, _ate, agrupar, com_custo: bool = None) -> Resultado:
    com_custo = acesso.pode("valores.custo") if com_custo is None else com_custo
    itens = [{**r, "tipo": "Produto", "minimo": r["estoque_baixo"]} for r in catalogo_dados.PRODUTOS.listar() if r["ativo"]]
    itens += [{**r, "tipo": "Serviço", "minimo": False, "estoque": None} for r in catalogo_dados.SERVICOS.listar() if r["ativo"]]
    linhas = []

    def resumir(g):
        margens = [m[1] for m in (catalogo_dados.margem(r["custo"], r["preco"]) for r in g) if m]
        em_estoque = [r["custo"] * r["estoque"] // 1000 for r in g if r["estoque"] and r["custo"] is not None]
        return {"itens": len(g), "produtos": sum(r["tipo"] == "Produto" for r in g), "servicos": sum(r["tipo"] == "Serviço" for r in g),
                "sem_preco": sum(bool(r["sem_preco"]) for r in g), "minimo": sum(r["minimo"] for r in g),
                "margem": sum(margens) / len(margens) if margens else None, "estoque": sum(em_estoque) if em_estoque else None}
    for nome, g in _agrupar(itens, agrupar, {"Categoria": lambda r: r["categoria"], "Tipo": lambda r: r["tipo"]}):
        linhas.append({"nome": nome, **resumir(g)})
    t = resumir(itens)
    ultimo = ("Estoque a custo", "moedas", t["estoque"], REAIS, "") if com_custo else ("Serviços", "servicos", t["servicos"], INTEIRO, "")
    colunas = [Coluna("nome", agrupar, TEXTO, 190), Coluna("itens", "Itens ativos"), Coluna("produtos", "Produtos", INTEIRO, 90, True), Coluna("servicos", "Serviços", INTEIRO, 90, True),
               Coluna("sem_preco", "Sem preço"), Coluna("minimo", "Estoque baixo", INTEIRO, 110)]
    if com_custo:
        colunas += [Coluna("margem", "Margem média", PERCENTUAL, 120), Coluna("estoque", "Estoque a custo", REAIS, 130)]
    return Resultado(
        [("Itens ativos", "produtos", t["itens"], INTEIRO, f"{t['produtos']} produtos e {t['servicos']} serviços"),
         ("Sem preço", "alerta", t["sem_preco"], INTEIRO, "para completar" if t["sem_preco"] else ""),
         ("Estoque baixo", "pacote", t["minimo"], INTEIRO, "para repor" if t["minimo"] else ""), ultimo],
        colunas, linhas, t, f"Itens por {agrupar.lower()}", _barras(linhas, "nome", "itens"),
        "Situação de hoje, só com itens ativos." + (" A margem média considera os itens com custo e preço de venda." if com_custo else ""))


RELATORIOS = (
    Relatorio("leads", "Captar", "Leads captados", "Quantas empresas novas entraram e quantas podem ser contatadas.", leads_captados, ("Cidade", "Categoria", "Mês"), permissao="leads.usar"),
    Relatorio("buscas", "Captar", "Buscas realizadas", "Quais buscas trazem mais empresas novas.", buscas_realizadas, ("Cidade", "Tipo ou nome", "Mês"), permissao="leads.usar"),
    Relatorio("funil", "Vender", "Conversão do funil", "Em que etapa as empresas param e quanto tempo ficam em cada uma.", funil_conversao, permissao="funil.usar"),
    Relatorio("negociacoes", "Vender", "Ganhos e perdas", "O que foi vendido, o que foi perdido e por quê.", negociacoes_encerradas,
              ("Serviço", "Motivo da perda", "Cidade", "Mês"), permissao="funil.usar"),
    Relatorio("vendas", "Vender", "Vendas", "Quanto foi vendido, para quem, por quem e com que margem.", vendas, ("Mês", "Cliente", "Vendedor", "Cidade"), permissao="pedidos.ver"),
    Relatorio("itens", "Vender", "Itens vendidos", "Quais produtos, locações e serviços trazem mais receita.", itens_vendidos, ("Item", "Categoria", "Tipo"),
              permissao="pedidos.ver"),
    Relatorio("recebimentos", "Vender", "Recebimentos", "O que já entrou, o que vai vencer e o que está atrasado.", recebimentos,
              ("Mês", "Cliente", "Forma de pagamento", "Vendedor"), A_VENCER, "pedidos.ver"),
    Relatorio("clientes", "Vender", "Clientes", "De onde vêm os clientes e quais cadastros estão incompletos.", clientes_cadastrados,
              ("Origem", "Cidade", "Atividade", "Tipo", "Mês"), permissao="clientes.usar"),
    Relatorio("catalogo", "Vender", "Produtos e serviços", "Preços que faltam, estoque baixo e margem por categoria.", catalogo, ("Categoria", "Tipo"), (), permissao="catalogo.usar"),
    Relatorio("campanhas", "Divulgar", "Campanhas", "Quantas pessoas receberam, responderam ou pediram para sair.", campanhas, permissao="campanhas.usar"),
)


def disponiveis() -> list:
    """Os relatórios que o perfil do usuário pode abrir: só sobre os módulos que ele já usa."""
    return [r for r in RELATORIOS if acesso.pode(r.permissao)]
