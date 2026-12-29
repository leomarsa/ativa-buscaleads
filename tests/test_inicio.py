import tkinter as tk
from datetime import date, timedelta

import pytest

import acesso
import boas_vindas
import clientes_dados
import database
import emitente
import funil_dados as F
import inicio_dados as I
import leads
import vendas_dados as V
from conftest import EMPRESAS
from test_dados import P

pytestmark = pytest.mark.usefixtures("banco", "cofre_falso")
SENHA = "senha-forte-1"


def dia(n):
    return (date.today() + timedelta(days=n)).isoformat()


def no_funil(**acoes):
    """Põe as três empresas no funil. acoes: nome curto -> (ação, dias, hora)."""
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    F.adicionar([l["id"] for l in leads.listar()], "", dia(0), 50)
    ids = {o["nome"]: o["id"] for o in F.abertas()}
    with database.conexao() as con:
        con.execute("UPDATE oportunidades SET acao_data = ?", (dia(0),))
        for nome, (acao, dias, hora) in acoes.items():
            con.execute("UPDATE oportunidades SET acao = ?, acao_data = ?, acao_hora = ? WHERE id = ?",
                        (acao, dia(dias), hora, next(i for n, i in ids.items() if nome in n)))
    return ids


def pedido(valor=100000, vence=30, confirmar=True, **extra):
    cliente = clientes_dados.salvar({"tipo": "J", "nome": f"Cliente {valor}", "municipio": "Cuiabá", "uf": "MT"})
    item = V.montar_item({"tipo": "servico", "descricao": "Serviço", "quantidade": "1", "preco": f"{valor // 100}"})
    d = {**V.novo(cliente), "itens": [item], "parcelas": V.gerar_parcelas(valor, 1, dia(max(vence, 0))), **extra}
    i = V.salvar(d)
    if confirmar:
        V.confirmar(i)
    if vence < 0:
        with database.conexao() as con:
            con.execute("UPDATE pedido_parcelas SET vencimento = ? WHERE pedido_id = ?", (dia(vence), i))
    return i


def titulos():
    return [i["titulo"] for i in I.pendencias()["itens"]]


def test_vazio():
    p = I.pendencias()
    assert (p["itens"], p["proximos"], p["total"]) == ([], [], 0) and p["dias"] == [(dia(n), 0, False) for n in range(7)]
    v = I.vendas_do_mes()
    assert v["meta"] is None and [n for _, n in v["meses"]] == [0] * I.MESES and [n for _, n in I.caminho()] == [0] * 6
    assert I.negociacoes() == {"n": 0, "valor": 0, "atrasadas": 0}
    assert [n for _, n in I.leads_por_semana()] == [0] * I.SEMANAS


def test_funil_em_ordem_de_urgencia():
    no_funil(Central=("Ligar", 0, "14:00"), Drogaria=("Pedir decisão", -2, ""), Fone=("Visita técnica", 1, ""))
    p = I.pendencias()
    assert [(i["quando"], i["titulo"]) for i in p["itens"]] == [("Atrasada 2 dias", "Pedir decisão a =Drogaria Ação"), ("14:00", "Ligar para Farmácia Central")]
    assert p["total"] == 2 and [(i["dia"], i["titulo"]) for i in p["proximos"]] == [(dia(1), p["proximos"][0]["titulo"])] and "Visita técnica: " in p["proximos"][0]["titulo"]
    assert p["proximos"][0]["quando"] == "Amanhã" and p["dias"][:3] == [(dia(0), 2, True), (dia(1), 1, False), (dia(2), 0, False)]
    assert I.negociacoes()["atrasadas"] == 1
    assert I.frase("Visita técnica", "X") == "Visita técnica: X"


def test_primeiros_contatos_ficam_em_uma_linha():
    no_funil()
    i, = I.pendencias()["itens"]
    assert (i["titulo"], i["tipo"], i["n"]) == ("Fazer o primeiro contato com 3 empresas", "funil", 3) and i["detalhe"].endswith("e mais 1")


def test_retorno_de_negociacao_encerrada():
    ids = no_funil(Central=("Ligar", 5, ""), Drogaria=("Ligar", 5, ""), Fone=("Ligar", 5, ""))
    F.ganhar(ids["Farmácia Central"], "Site", 100000, dia(0), "Pedir indicação", dia(10))
    assert titulos() == [] and I.caminho()[-1][1] == 1
    with database.conexao() as con:
        con.execute("UPDATE oportunidades SET acao_data = ? WHERE id = ?", (dia(0), ids["Farmácia Central"]))
    i, = I.pendencias()["itens"]
    assert (i["titulo"], i["tipo"], i["alvo"]) == ("Pedir indicação a Farmácia Central", "ficha", ids["Farmácia Central"])


def test_vendas_entram_na_agenda():
    vencido = pedido(200000, vence=-5)
    pedido(300000, vence=1, entrega=dia(0))
    pedido(400000, confirmar=False, validade=dia(1))
    pedido(500000, confirmar=False, validade=dia(20))
    p = I.pendencias()
    assert [i["titulo"] for i in p["itens"]] == ["Cobrar R$ 2.000,00 de Cliente 200000", "Fazer a entrega para Cliente 300000", "Retomar o orçamento de Cliente 400000"]
    assert p["itens"][0]["quando"] == "Atrasada 5 dias" and [i["titulo"] for i in p["proximos"]] == ["A receber: R$ 3.000,00 de Cliente 300000"]
    v = I.vendas_do_mes()
    assert (v["mes"]["valor"], v["atrasado"], v["orcamentos"]["n"], v["meses"][-1][1]) == (500000, 200000, 2, 500000)
    V.receber(V.obter(vencido)["parcelas"][0]["id"], dia(0), "Pix")
    assert not any(t.startswith("Cobrar") for t in titulos()) and I.vendas_do_mes()["atrasado"] == 0


def test_sugestoes_somem_quando_resolvidas():
    assert [s["tipo"] for s in I.sugestoes()] == ["buscar", "vendas", "aprovar", "agente", "emitente"]
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    emitente.salvar({"razao_social": "Empresa"})
    pedido()
    assert [(s["tipo"], s["titulo"]) for s in I.sugestoes()][0] == ("fornecedores", "Levar 3 leads para o funil")
    assert [s["tipo"] for s in I.sugestoes()] == ["fornecedores", "aprovar", "agente"]
    with database.conexao() as con:
        con.execute("UPDATE buscas SET criada_em = ?", (dia(-9) + " 08:00:00",))
    assert next(s for s in I.sugestoes() if s["tipo"] == "buscar")["detalhe"] == "A última foi há 9 dias."


def test_locacao_entrega_e_depois_devolucao():
    i = pedido(entrega=dia(0), devolucao=dia(0))
    assert titulos() == ["Fazer a entrega para Cliente 100000"]
    V.iniciar(i)
    assert titulos() == ["Receber a devolução de Cliente 100000"]
    V.concluir(i)
    assert titulos() == []


def test_copiloto(monkeypatch):
    monkeypatch.setattr(boas_vindas, "contagem", lambda: {"Para aprovar": 10})
    monkeypatch.setattr(boas_vindas, "respostas_abertas", lambda: 1)
    p = I.pendencias()
    assert [i["titulo"] for i in p["itens"]] == ["Aprovar 10 mensagens de boas-vindas", "Ler 1 resposta às boas-vindas"] and p["total"] == 11


def test_leads_por_semana():
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    with database.conexao() as con:
        for i, l in enumerate(leads.listar()):
            con.execute("UPDATE leads SET criado_em = ? WHERE id = ?", (dia((0, -7, -400)[i]) + " 08:00:00", l["id"]))
    assert [n for _, n in I.leads_por_semana()] == [0] * (I.SEMANAS - 2) + [1, 1]


def test_guia_some_quando_o_trabalho_comeca():
    assert [p["feito"] for p in I.passos()] == [False] * 5
    emitente.salvar({"razao_social": "Empresa"})
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    assert [p["feito"] for p in I.passos()] == [True, True, False, False, False]
    F.adicionar([leads.listar()[0]["id"]], "", dia(0), 5)
    assert I.passos() == []


def test_guia_ocultado():
    I.ocultar_passos()
    assert I.passos() == []


def test_cada_perfil_ve_o_que_pode():
    acesso.criar_administrador({"nome": "Ana Admin", "login": "ana"}, SENHA, SENHA)
    pedido(200000, vence=-5)
    no_funil(Central=("Ligar", 0, ""))
    so_leads = acesso.salvar_perfil("Só leads", "", ["leads.usar"])
    for login, perfil in (("rui", 3), ("lia", so_leads)):
        acesso.salvar({"nome": login.title(), "login": login, "perfil_id": perfil}, senha="provisoria1", confirmacao="provisoria1")
        acesso.entrar(login, "provisoria1")
        acesso.trocar_senha("provisoria1", SENHA, SENHA)
        acesso.entrar("ana", SENHA)
    assert any(t.startswith("Cobrar") for t in titulos())
    acesso.entrar("rui", SENHA)                    # vendedor: só os próprios pedidos
    assert titulos() and not any(t.startswith("Cobrar") for t in titulos()) and not I.vendas_do_mes()["todos"]
    acesso.entrar("lia", SENHA)
    assert titulos() == [] and I.passos() == []


# ------------------------------------------------------------ tela
@pytest.fixture
def abrir(monkeypatch):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import indicadores
    import main

    def fora(*a):
        raise indicadores.ErroFonte("Sem conexão com a fonte.")
    monkeypatch.setattr(indicadores, "clima", fora)
    monkeypatch.setattr(indicadores, "dolar", fora)
    abertos = []

    def f():
        a = main.App()
        abertos.append(a)
        a.geometry("1366x768")
        a.update()
        return a
    yield f
    for a in abertos:
        a._encerrando = True
        a.destroy()


def links(t):
    return [f.link for f in t.lista.corpo.winfo_children() if hasattr(f, "link") and not f.link.sugestao]


def test_tela_do_guia_ao_dia_a_dia(abrir, monkeypatch):
    app = abrir()
    t = app.tela("dashboard")
    assert t.q_guia.winfo_ismapped() and not t.q_hoje.winfo_ismapped() and not t.bt_buscar.winfo_ismapped()
    t._ocultar_guia()
    app.update()
    assert t.q_hoje.winfo_ismapped() and t.q_vendas.winfo_ismapped() and t.bt_buscar.winfo_ismapped() and links(t) == []
    ids = no_funil(Central=("Ligar", 0, ""), Drogaria=("Ligar", 9, ""), Fone=("Ligar", 9, ""))
    pedido(200000, vence=-5)
    app.dados_alterados()
    app.update()
    assert [l.cget("text") for l in links(t)] == ["Receber", "Registrar contato"]
    abertas = []
    monkeypatch.setattr(t, "_janela", lambda classe, *a: abertas.append((classe.__name__, a[0]["id"])))
    for l in links(t):
        l.event_generate("<Button-1>")
        app.update()
    assert [n for n, _ in abertas] == ["JanelaReceber", "JanelaContato"] and abertas[1][1] == ids["Farmácia Central"]
    for aba in ("cidades", "categorias", "buscas"):
        t.abas.escolher(aba)
        app.update()
        assert t.ranking.winfo_ismapped() == (aba != "buscas")
    assert len(t.buscas.visiveis) == 1
    F.retirar(ids["Farmácia Central"])             # a linha ficou velha: atualiza, sem erro inesperado
    avisos = []
    monkeypatch.setattr("estilo.erro", lambda *a: avisos.append(a[1]))
    t._ir("contato", ids["Farmácia Central"])
    assert avisos and [l.cget("text") for l in links(t)] == ["Receber"]


def test_tela_de_quem_so_capta(abrir):
    acesso.criar_administrador({"nome": "Ana Admin", "login": "ana"}, SENHA, SENHA)
    perfil = acesso.salvar_perfil("Só leads", "", ["leads.usar"])
    acesso.salvar({"nome": "Lia", "login": "lia", "perfil_id": perfil}, senha="provisoria1", confirmacao="provisoria1")
    acesso.entrar("lia", "provisoria1")
    acesso.trocar_senha("provisoria1", SENHA, SENHA)
    acesso.sair()
    app = abrir()
    app.entrada.v["login"].set("lia")
    app.entrada.v["senha"].set(SENHA)
    app.entrada.bt.invoke()
    app.update()
    t = app.tela("dashboard")
    assert t.q_leads.winfo_ismapped() and not any(q.winfo_ismapped() for q in (t.q_guia, t.q_hoje, t.q_vendas, t.q_caminho)) and not t.bt_config.winfo_ismapped()


def test_escolher_o_dia_na_semana(abrir):
    no_funil(Central=("Ligar", 0, ""), Drogaria=("Ligar", 2, "09:00"), Fone=("Ligar", 9, ""))
    app = abrir()
    t = app.tela("dashboard")
    t.semana.escolher(2)
    app.update()
    assert [l.cget("text") for l in links(t)] == ["Registrar contato"] and [i["titulo"] for _, itens in t._mostrado[2] for i in itens] == ["Ligar para =Drogaria Ação"]
    t.semana.escolher(3)
    app.update()
    assert links(t) == []
    t.semana.escolher(-1)
    assert t.semana.escolhido == 0


def test_valor_resumido():
    from dashboard import resumido
    assert [resumido(v) for v in (0, 85000, 1250000, 99999900, 120000000)] == ["0", "R$ 850", "12,5 mil", "1 mi", "1,2 mi"]


def test_numero_grande_nao_fica_cortado(abrir):
    pedido(999999900)
    app = abrir()
    app.geometry("1160x600")
    app.update()
    valor = app.tela("dashboard").numeros["mes"].valor
    assert valor.cget("text") == "R$ 9.999.999" and valor.winfo_reqwidth() <= valor.master.winfo_width()
