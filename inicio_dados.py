"""Tela Início: a agenda da semana, os números do mês, as sugestões e os primeiros passos (SQLite). Use somente na thread principal.

Cada parte segue a permissão da tela de onde vêm os dados: quem não abre o Funil não vê as ações do Funil aqui.
"""
from datetime import date, timedelta

import acesso
import boas_vindas
import catalogo_dados as C
import database
import emitente
import funil_dados as F
import leads
import vendas_dados as V
from database import conexao

SEMANAS = 7
MESES = 6                       # meses do gráfico de vendas, com o atual
DIAS_AGENDA = 7                 # hoje e os próximos seis dias
DIAS_SEM_BUSCA = 7
SEMANA = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
MES = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez")
DIAS_ORCAMENTO = 2              # o orçamento aparece nos últimos dias de validade
OCULTAR = "inicio_passos_ocultos"
# ação do funil -> começo da frase, antes do nome da empresa
FRASES = {F.PRIMEIRO_CONTATO: "Fazer o primeiro contato com", "Ligar": "Ligar para", "Última tentativa por e-mail": "Fazer a última tentativa por e-mail com",
          "Enviar informações": "Enviar informações para", "Marcar reunião ou visita": "Marcar reunião ou visita com",
          "Fazer reunião ou visita": "Fazer reunião ou visita com", "Montar proposta": "Montar proposta para",
          "Confirmar recebimento da proposta": "Confirmar recebimento da proposta com", "Tirar dúvidas": "Tirar dúvidas de",
          "Pedir decisão": "Pedir decisão a", "Conferir satisfação": "Conferir satisfação de", "Pedir indicação": "Pedir indicação a",
          "Oferecer outro serviço": "Oferecer outro serviço a", "Retomar o contato": "Retomar o contato com"}
ICONES = {"Ligar": "telefone", F.PRIMEIRO_CONTATO: "fornecedores", "Última tentativa por e-mail": "email", "Enviar informações": "email",
          "Marcar reunião ou visita": "prazos", "Fazer reunião ou visita": "prazos"}


def frase(acao: str, empresa: str) -> str:
    return f"{FRASES[acao]} {empresa}" if acao in FRASES else f"{acao}: {empresa}"


def _quando(dias, d, hora) -> str:
    if dias > 0:
        return f"Atrasada {dias} dia{'s' if dias > 1 else ''}"
    if dias == 0:
        return hora or "Hoje"
    return ("Amanhã" if dias == -1 else f"{SEMANA[d.weekday()]}, {d:%d/%m}") + (f", {hora}" if hora else "")


def _item(dia, titulo, detalhe, icone, botao, tipo, alvo=None, hora="", n=1) -> dict:
    """dia: AAAA-MM-DD da ação. tipo e alvo: o que a tela abre."""
    d = date.fromisoformat(dia)
    dias = (date.today() - d).days
    return {"dia": dia, "dias": dias, "quando": _quando(dias, d, hora), "titulo": titulo, "detalhe": detalhe,
            "icone": icone, "botao": botao, "tipo": tipo, "alvo": alvo, "hora": hora, "n": n}


def _do_funil(hoje, fim) -> list:
    r, novas = [], {}
    for o in F.abertas():
        if o["acao_data"] > fim:
            continue
        if o["acao"] == F.PRIMEIRO_CONTATO and not o["acao_hora"]:
            novas.setdefault(max(o["acao_data"], hoje), []).append(o)
            continue
        valor = F.mostrar_valor(o["valor"])
        r.append(_item(o["acao_data"], frase(o["acao"], o["nome"]), f"Funil, etapa {F.ETAPAS[o['etapa']]}" + (f", {valor}" if valor else ""),
                       ICONES.get(o["acao"], "funil"), "Registrar contato", "contato", o["id"], o["acao_hora"]))
    for grupo in novas.values():                    # os primeiros contatos do mesmo dia ficam em uma linha
        o = grupo[0]
        if len(grupo) == 1:
            r.append(_item(o["acao_data"], frase(o["acao"], o["nome"]), f"Funil, etapa {F.ETAPAS[o['etapa']]}", "fornecedores", "Registrar contato", "contato", o["id"]))
        else:
            nomes = ", ".join(o["nome"] for o in grupo[:2]) + (f" e mais {len(grupo) - 2}" if len(grupo) > 2 else "")
            r.append(_item(o["acao_data"], f"Fazer o primeiro contato com {len(grupo)} empresas", nomes, "fornecedores", "Abrir funil", "funil", n=len(grupo)))
    for o in F.encerradas():
        if o["acao_data"] and o["acao_data"] <= fim:
            r.append(_item(o["acao_data"], frase(o["acao"], o["nome"]),
                           f"Funil, {'venda fechada' if o['desfecho'] == F.GANHO else 'negociação perdida'} em {F.mostrar_data(o['encerrada_em'])}",
                           ICONES.get(o["acao"], "clientes"), "Abrir ficha", "ficha", o["id"]))
    return r


def _entrega(p: dict) -> tuple:
    """(data, frase) da próxima movimentação do pedido, ou ("", "")."""
    if p["situacao"] == V.CONFIRMADO and p["entrega"]:
        return p["entrega"], "Fazer a entrega para"
    if p["situacao"] in (V.CONFIRMADO, V.ANDAMENTO) and p["devolucao"]:
        return p["devolucao"], "Receber a devolução de"
    return (p["entrega"], "Concluir a entrega para") if p["situacao"] == V.ANDAMENTO else ("", "")


def _de_vendas(hoje, fim, pedidos, parcelas) -> list:
    r, orcamentos, receber = [], [], acesso.pode("pedidos.receber")
    for x in parcelas:
        if not x["recebida_em"] and x["vencimento"] <= fim:
            r.append(_item(x["vencimento"], f"{'Cobrar' if x['vencimento'] <= hoje else 'A receber:'} {C.reais(x['valor'])} de {x['cliente']}",
                           f"Pedido {x['numero_pedido']}, parcela {x['parcela']}, vencimento {x['vencimento_br']}", "moedas",
                           "Receber" if receber else "Abrir pedido", "receber" if receber else "pedido", x if receber else x["pedido_id"]))
    limite = (date.today() + timedelta(days=DIAS_ORCAMENTO)).isoformat()
    for p in pedidos:
        dia, texto = _entrega(p)
        if dia and dia <= fim:
            r.append(_item(dia, f"{texto} {p['cliente']}", f"Pedido {p['numero']}, {p['total_reais']}", "pacote", "Abrir pedido", "pedido", p["id"]))
        elif p["situacao"] == V.ORCAMENTO and hoje <= p["validade"] <= limite:
            orcamentos.append(_item(hoje, f"Retomar o orçamento de {p['cliente']}", f"Orçamento {p['numero']}, {p['total_reais']}, vale até {p['validade_br']}",
                                    "licitacoes", "Abrir orçamento", "pedido", p["id"]))
    return r + orcamentos


def _do_copiloto(hoje) -> list:
    r, n = [], boas_vindas.contagem()["Para aprovar"]
    if n and acesso.pode("envios.liberar"):
        r.append(_item(hoje, f"Aprovar {n} mensagens de boas-vindas" if n > 1 else "Aprovar 1 mensagem de boas-vindas",
                       "Preparadas pelo Copiloto IA" if boas_vindas.teste() else "Copiloto IA. Antes, envie um teste para o seu número.", "agente", "Revisar", "aprovar", n=n))
    n = boas_vindas.respostas_abertas()
    if n:
        r.append(_item(hoje, f"Ler {n} respostas às boas-vindas" if n > 1 else "Ler 1 resposta às boas-vindas", "Copiloto IA, aguardando a sua decisão",
                       "whatsapp", "Ver respostas", "respostas", n=n))
    return r


def _vendas() -> tuple:
    return (V.listar(), V.parcelas()) if acesso.pode_tela("vendas") else ([], [])


def pendencias() -> dict:
    """{"itens": o que vence até hoje, do mais atrasado para o mais tranquilo; "proximos": os dias seguintes, em ordem; "total": ações até hoje;
    "dias": [(data, ações, há atraso)] da semana que começa hoje. O atraso conta no dia de hoje}."""
    agora = date.today()
    hoje, fim = agora.isoformat(), (agora + timedelta(days=DIAS_AGENDA - 1)).isoformat()
    todos = _de_vendas(hoje, fim, *_vendas())
    if acesso.pode_tela("funil"):
        todos += _do_funil(hoje, fim)
    if acesso.pode_tela("agente"):
        todos += _do_copiloto(hoje)
    todos.sort(key=lambda i: (-i["dias"], not i["hora"], i["hora"]))
    itens, proximos = [i for i in todos if i["dias"] >= 0], [i for i in todos if i["dias"] < 0]
    dias = [(hoje, sum(i["n"] for i in itens), any(i["dias"] > 0 for i in itens))]
    for n in range(1, DIAS_AGENDA):
        d = (agora + timedelta(days=n)).isoformat()
        dias.append((d, sum(i["n"] for i in proximos if i["dia"] == d), False))
    return {"itens": itens, "proximos": proximos, "total": dias[0][1], "dias": dias}


def vendas_do_mes() -> dict:
    """Só os pedidos que a pessoa pode ver. meta: soma das metas dos vendedores, ou None. meses: [(mês, valor vendido)], até o atual."""
    primeiro = date.today().replace(day=1)
    pedidos, parcelas = _vendas()
    r = V.resumo(pedidos)
    fim = (V.somar_meses(primeiro, 1) - timedelta(days=1)).isoformat()
    meta = sum(v["meta"] or 0 for v in V.desempenho(primeiro.isoformat(), fim))
    meses = []
    for n in range(MESES - 1, -1, -1):
        m = V.somar_meses(primeiro, -n)
        meses.append((MES[m.month - 1], sum(p["total"] for p in pedidos if p["situacao"] in V.VENDIDOS and p["confirmado_em"][:7] == m.isoformat()[:7])))
    return {**r, "meta": meta or None, "atrasado": sum(x["valor"] for x in parcelas if x["atrasada"]), "todos": acesso.pode("pedidos.todos"), "meses": meses}


def negociacoes() -> dict:
    """Negociações abertas: quantas, a soma dos valores informados e quantas estão com a ação atrasada."""
    abertas = F.abertas()
    return {"n": len(abertas), "valor": sum(o["valor"] or 0 for o in abertas), "atrasadas": sum(F.atraso(o) > 0 for o in abertas)}


def caminho() -> list:
    """[(etapa, quantidade)] do primeiro contato à venda ganha."""
    abertas, mes = F.abertas(), date.today().isoformat()[:7]
    ganhas = sum(1 for o in F.encerradas() if o["desfecho"] == F.GANHO and o["encerrada_em"][:7] == mes)
    return [*((nome, sum(o["etapa"] == e for o in abertas)) for e, nome in F.ETAPAS.items()), ("Ganhas no mês", ganhas)]


def sugestoes() -> list:
    """O que vale a pena fazer quando a agenda está leve, pelo que falta de fato no programa. Mesmo formato dos passos, com icone."""
    con, r = conexao(), []

    def por(permissao, falta, icone, titulo, detalhe, botao, tipo):
        if acesso.pode(permissao) and falta:
            r.append({"icone": icone, "titulo": titulo, "detalhe": detalhe, "botao": botao, "tipo": tipo})
    if acesso.pode_tela("funil"):
        n = con.execute("SELECT COUNT(*) FROM leads WHERE id NOT IN (SELECT lead_id FROM oportunidades)").fetchone()[0]
        por("leads.usar", n, "funil", f"Levar {n} leads para o funil" if n > 1 else "Levar 1 lead para o funil", "Já estão salvos, mas ainda sem próxima ação." if n > 1
            else "Já está salvo, mas ainda sem próxima ação.", "Ver leads", "fornecedores")
    ultima = con.execute("SELECT MAX(criada_em) FROM buscas").fetchone()[0]
    parado = (date.today() - date.fromisoformat(ultima[:10])).days if ultima else None
    por("leads.usar", parado is None or parado >= DIAS_SEM_BUSCA, "buscar", "Fazer uma nova busca", f"A última foi há {parado} dias." if parado else
        "Escolha o tipo de negócio e a cidade.", "Buscar leads", "buscar")
    por("pedidos.criar", not con.execute("SELECT 1 FROM pedidos LIMIT 1").fetchone(), "licitacoes", "Montar o primeiro orçamento",
        "Sai em PDF e vira pedido quando o cliente confirmar.", "Abrir vendas", "vendas")
    if acesso.pode_tela("vendas"):
        por("valores.custo", V.vendedores() and not con.execute("SELECT 1 FROM vendedor_metas WHERE meta > 0 LIMIT 1").fetchone(), "alvo", "Definir a meta de vendas",
            "O avanço do mês passa a aparecer nesta tela.", "Definir meta", "metas")
    por("envios.liberar", boas_vindas.teste() is None, "whatsapp", "Confirmar o WhatsApp", "Envie um teste para o seu próprio número.", "Enviar teste", "aprovar")
    if acesso.pode_tela("agente"):
        por("copiloto.usar", not con.execute("SELECT 1 FROM agente_tarefas WHERE ativa = 1 LIMIT 1").fetchone(), "agente", "Programar buscas automáticas",
            "O Copiloto IA procura empresas novas no horário que você escolher.", "Abrir Copiloto", "agente")
    e = emitente.obter()
    por("sistema.configurar", not (e["razao_social"] or e["nome_fantasia"]), "clientes", "Preencher os dados da empresa",
        "Nome e contato que saem nos orçamentos.", "Abrir cadastro", "emitente")
    return r


def leads_por_semana() -> list:
    """[(dd/mm do primeiro dia, leads novos)]. A última semana termina hoje."""
    inicio = date.today() - timedelta(days=7 * SEMANAS - 1)
    r = [[inicio + timedelta(days=7 * i), 0] for i in range(SEMANAS)]
    for dia, n in conexao().execute("SELECT substr(criado_em, 1, 10), COUNT(*) FROM leads WHERE criado_em >= ? GROUP BY 1", (inicio.isoformat(),)):
        i = (date.fromisoformat(dia) - inicio).days // 7
        if i < SEMANAS:                 # relógio do computador atrasado depois de uma busca
            r[i][1] += n
    return [(f"{d:%d/%m}", n) for d, n in r]


# ------------------------------------------------------------ primeiros passos
def passos() -> list:
    """[{"titulo", "detalhe", "botao", "tipo", "feito"}], ou [] quando o guia não aparece: já se usa o funil ou as vendas, ou foi ocultado."""
    con = conexao()
    if (not acesso.pode("sistema.configurar") or database.obter_config(OCULTAR) == "1"
            or con.execute("SELECT 1 FROM oportunidades UNION ALL SELECT 1 FROM pedidos LIMIT 1").fetchone()):
        return []
    e = emitente.obter()
    todos = (("Preencha os dados da empresa", "Nome e contato que saem nos orçamentos e nas mensagens.", "Abrir cadastro", "emitente",
              bool(e["razao_social"] or e["nome_fantasia"]), "sistema.configurar"),
             ("Faça a primeira busca", "Escolha o tipo de negócio e a cidade. Os leads ficam salvos neste computador.", "Buscar leads", "buscar",
              leads.totais()["leads"] > 0, "leads.usar"),
             ("Leve as empresas para o funil", "Cada empresa ganha uma próxima ação com data, e ela aparece nesta tela no dia certo.", "Abrir funil", "funil",
              False, "funil.usar"),
             ("Confirme o WhatsApp", "Envie um teste para o seu próprio número antes de falar com clientes.", "Enviar teste", "aprovar",
              boas_vindas.teste() is not None, "envios.liberar"),
             ("Cadastre a equipe", "Crie o administrador e dê a cada pessoa um perfil de acesso.", "Usuários e perfis", "usuarios", acesso.ativo(), "usuarios.gerir"))
    return [dict(zip(("titulo", "detalhe", "botao", "tipo", "feito"), p)) for p in todos if acesso.pode(p[5])]


def ocultar_passos():
    database.salvar_config(OCULTAR, "1")
