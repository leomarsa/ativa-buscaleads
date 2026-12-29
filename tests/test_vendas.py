"""Gestão de vendas. Clientes, produtos e valores são fictícios."""
import csv
import tkinter as tk
from datetime import date, timedelta

import pytest

import acesso
import catalogo_dados as C
import clientes_dados
import exportacao
import funil_dados as F
import leads
import vendas_dados as V

HOJE = date.today().isoformat()


def dia(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def base(banco):
    """Cliente, um produto para venda com 5 no estoque e outro só para locação, com 3 peças."""
    cliente = clientes_dados.salvar({"tipo": "J", "nome": "Empresa Exemplo Ltda", "municipio": "Cuiabá", "uf": "MT"})
    totem = C.PRODUTOS.salvar({"nome": "Totem", "finalidade": "venda", "custo": "600", "preco": "1.000", "estoque": "5"})
    painel = C.PRODUTOS.salvar({"nome": "Painel", "finalidade": "locacao", "preco_locacao": "200", "estoque": "3"})
    return {"cliente": cliente, "totem": totem, "painel": painel}


def item(base, tipo="produto", **extra):
    return V.montar_item({"tipo": tipo, "produto_id": base["totem" if tipo == "produto" else "painel"], "descricao": "Totem" if tipo == "produto" else "Painel",
                          "quantidade": "2", "preco": "1.000" if tipo == "produto" else "200", "custo": 60000 if tipo == "produto" else None, **extra})


def pedido(base, *itens, **extra):
    return V.salvar({**V.novo(base["cliente"]), "itens": list(itens) or [item(base)], **extra})


def estoque(base):
    return C.PRODUTOS.obter(base["totem"])["estoque"]


def test_item_e_desconto():
    i = V.montar_item({"descricao": " Cabo  HDMI ", "quantidade": "2,5", "preco": "9,99", "desconto": "10%"})
    assert (i["descricao"], V.bruto(i), i["desconto"], i["total"], V.mostrar_desconto(i)) == ("Cabo HDMI", 2498, 250, 2248, "10%")
    i = V.montar_item({"tipo": "locacao", "descricao": "Painel", "quantidade": "2", "periodos": "3", "preco": "200", "desconto": "100", "custo": 5})
    assert (i["total"], i["periodo"], i["custo"], V.mostrar_desconto(i)) == (110000, "Diária", None, "100,00")
    assert [V.ler_desconto(t) for t in ("", "50", "7,5%", "100 %")] == [(0, None), (5000, None), (0, 750), (0, 10000)]
    for ruim in ({"descricao": "", "quantidade": "", "preco": "x"}, {"descricao": "a", "quantidade": "1", "preco": "10", "desconto": "11"},
                 {"descricao": "a", "quantidade": "0", "preco": "1"}, {"descricao": "a", "quantidade": "1", "preco": "1", "desconto": "101%"},
                 {"descricao": "a", "quantidade": "1", "preco": "1", "tipo": "locacao", "periodos": "0"}):
        with pytest.raises(V.ErroVenda):
            V.montar_item(ruim)


def test_totais_e_margem(base):
    t = V.totais([item(base)], 0, 1000, 5000, 0)
    assert (t["subtotal"], t["desconto"], t["total"], t["custo"], t["lucro"]) == (200000, 20000, 185000, 120000, 60000) and round(t["margem"], 1) == 33.3
    assert V.totais([item(base), item(base, "locacao")])["margem"] is None
    with pytest.raises(V.ErroVenda):
        V.totais([item(base)], 200001)


def test_parcelas():
    p = V.gerar_parcelas(10000, 3, "2027-01-31", entrada=1, data_entrada="2027-01-05")
    assert [(x["vencimento"], x["valor"]) for x in p] == [("2027-01-05", 1), ("2027-01-31", 3333), ("2027-02-28", 3333), ("2027-03-31", 3333)]
    assert [x["vencimento"] for x in V.gerar_parcelas(100, 2, "2027-01-31", "A cada 15 dias")] == ["2027-01-31", "2027-02-15"]
    p = V.gerar_parcelas(30000, 3, "2027-01-10")
    p[0]["recebida_em"] = "2027-01-10"
    assert [x["valor"] for x in V.ajustar_parcelas(p, 40001)] == [10000, 15000, 15001]
    assert [x["valor"] for x in V.ajustar_parcelas(p, 10000)] == [10000]            # as abertas somem quando não falta nada
    with pytest.raises(V.ErroVenda):
        V.ajustar_parcelas(p, 9999)
    so_recebida = V.ajustar_parcelas(p, 10000)
    assert [x["valor"] for x in V.ajustar_parcelas(so_recebida, 12000)] == [10000, 2000]
    assert [x["valor"] for x in V.mudar_parcela(p, 1, "2027-02-10", 5000, "Pix")] == [10000, 5000, 15000]
    assert [x["valor"] for x in V.mudar_parcela(p, 2, "2027-02-10", 5000, "Pix")] == [10000, 15000, 5000]
    for n, valor in ((0, 100), (1, 20000), (1, 0)):
        with pytest.raises(V.ErroVenda):
            V.mudar_parcela(p, n, "2027-02-10", valor, "")


def test_do_orcamento_ao_recebimento(base):
    pid = pedido(base, entrega=dia(5))
    p = V.obter(pid)
    assert (p["situacao"], p["total"], p["aberto"], p["numero"], len(p["parcelas"])) == ("orcamento", 200000, 0, "00001", 1) and estoque(base) == 5000
    with pytest.raises(V.ErroVenda):
        V.receber(p["parcelas"][0]["id"], HOJE, "Pix")                  # orçamento não recebe
    V.confirmar(pid)
    assert estoque(base) == 3000 and V.obter(pid)["confirmado_em"] == HOJE and V.obter(pid)["aberto"] == 200000
    with pytest.raises(V.ErroVenda):
        V.confirmar(pid)
    parcela = V.obter(pid)["parcelas"][0]["id"]
    with pytest.raises(V.ErroVenda):
        V.receber(parcela, dia(1), "Pix")
    V.receber(parcela, HOJE, "Pix")
    p = V.obter(pid)
    assert (p["recebido"], p["aberto"], p["vencimento"]) == (200000, 0, "")
    with pytest.raises(V.ErroVenda, match="Estorne"):
        V.cancelar(pid, "Desistiu")
    V.iniciar(pid)
    V.concluir(pid)
    with pytest.raises(V.ErroVenda):
        V.salvar(V.obter(pid), pid)
    with pytest.raises(V.ErroVenda):
        V.excluir(pid)
    V.reabrir(pid)
    V.estornar(parcela)
    V.cancelar(pid, "Desistiu")
    assert estoque(base) == 5000 and V.parcelas() == [] and V.obter(pid)["motivo"] == "Desistiu"
    V.reabrir(pid)
    p = V.obter(pid)
    assert (p["situacao"], p["confirmado_em"], p["motivo"]) == ("orcamento", "", "")
    assert [e["titulo"] for e in p["eventos"]][::-1] == ["Orçamento criado", "Pedido confirmado", "Parcela 1 recebida", "Em andamento", "Pedido concluído", "Pedido reaberto",
                                                         "Recebimento da parcela 1 estornado", "Pedido cancelado", "Pedido reaberto como orçamento"]
    V.excluir(pid)
    assert V.listar() == [] and pedido(base) == 2                      # o número de um orçamento excluído não volta


def test_estoque_acompanha_a_edicao_e_a_falta(base):
    pid = pedido(base)
    V.confirmar(pid)
    p = V.obter(pid)
    assert V.faltas([item(base, quantidade="5")], pedido_id=pid) == [] and len(V.faltas([item(base, quantidade="6")], pedido_id=pid)) == 1
    p["itens"] = [item(base, quantidade="7")]                          # mais do que há: sai o que existe
    p["parcelas"] = V.ajustar_parcelas(p["parcelas"], 700000)
    V.salvar(p, pid)
    assert estoque(base) == 0 and V.obter(pid)["itens"][0]["baixa"] == 5000 and V.obter(pid)["eventos"][0]["titulo"] == "Valor alterado"
    V.cancelar(pid, "x")
    assert estoque(base) == 5000


def test_edicao_guarda_o_que_foi_recebido(base):
    pid = pedido(base, parcelas=V.gerar_parcelas(200000, 2, HOJE))
    V.confirmar(pid)
    V.receber(V.obter(pid)["parcelas"][0]["id"], HOJE, "Pix")
    p = V.obter(pid)
    p["itens"].append(item(base, quantidade="1"))
    with pytest.raises(V.ErroVenda, match="soma"):
        V.salvar(p, pid)
    p["parcelas"] = V.ajustar_parcelas(p["parcelas"], 300000)
    V.salvar(p, pid)
    assert [(x["valor"], bool(x["recebida_em"])) for x in V.obter(pid)["parcelas"]] == [(100000, True), (200000, False)]
    velho = V.obter(pid)
    velho["parcelas"][0]["recebida_em"] = ""
    with pytest.raises(V.ErroVenda, match="recebimentos"):
        V.salvar(velho, pid)
    assert estoque(base) == 2000


def test_locacao_no_mesmo_periodo(base):
    um = pedido(base, item(base, "locacao"))
    with pytest.raises(V.ErroVenda, match="devolução"):
        V.confirmar(um)
    V.salvar({**V.obter(um), "entrega": dia(1), "devolucao": dia(3)}, um)
    V.confirmar(um)
    assert C.PRODUTOS.obter(base["painel"])["estoque"] == 3000         # a locação não tira do estoque
    outro = [item(base, "locacao")]
    assert V.faltas(outro, dia(3), dia(4)) == ["Painel: precisa de 2, há 1 livre no período."] and V.faltas(outro, dia(4), dia(5)) == []
    assert V.faltas(outro, dia(1), dia(3), um) == []
    V.concluir(um)
    assert V.faltas(outro, dia(3), dia(4)) == []


def test_erros_e_cliente_com_pedido(base):
    with pytest.raises(V.ErroVenda) as erro:
        V.salvar({**V.novo(), "validade": dia(-1), "devolucao": dia(2)})
    assert len(str(erro.value).splitlines()) == 4
    pedido(base)
    with pytest.raises(clientes_dados.ErroCliente, match="Inativar"):
        clientes_dados.excluir(base["cliente"])
    C.PRODUTOS.excluir(base["totem"])                                  # o item continua no pedido
    assert V.listar()[0]["cliente"] == "Empresa Exemplo Ltda" and V.obter(1)["itens"][0]["produto_id"] is None


def test_copia_e_funil(base):
    pid = pedido(base, referencia="Evento", desconto_pct=1000, parcelas=V.gerar_parcelas(180000, 2, HOJE))
    c = V.copia(pid)
    novo = V.salvar(c)
    assert (V.obter(novo)["total"], V.obter(novo)["referencia"], len(V.obter(novo)["parcelas"])) == (180000, "Evento", 1)
    leads.salvar_busca({"tipo": "lojas", "uf": "MT", "cidade": "Cuiabá"}, [{"place_id": "x1", "title": "Loja Exemplo"}], "Concluída", "", 1)
    F.adicionar([leads.listar()[0]["id"]], "Site", F.daqui_a(0), 5)
    F.editar(F.abertas()[0]["id"], valor=150000)
    o = F.abertas()[0]
    assert V.da_oportunidade(o["id"]) is None
    pid = V.salvar(V.novo_da_oportunidade(o, base["cliente"]))
    p = V.obter(pid)
    assert (p["total"], p["itens"][0]["descricao"], bool(p["itens"][0]["servico_id"]), V.da_oportunidade(o["id"])) == (150000, "Site", True, pid)


@pytest.fixture
def perfis(base, monkeypatch):
    """(entrar, ana, bruno): entrar troca quem está conectado e o que a pessoa pode fazer."""
    from database import conexao
    with conexao() as con:
        ids = [con.execute("INSERT INTO usuarios (nome, login, perfil_id, senha) VALUES (?, ?, 3, 'x')", (n, n.lower())).lastrowid for n in ("Ana", "Bruno")]

    def entrar(uid, *permissoes):
        monkeypatch.setattr(acesso, "usuario", lambda: {"id": uid, "nome": {ids[0]: "Ana", ids[1]: "Bruno"}[uid], "login": "x", "perfil": "x"})
        monkeypatch.setattr(acesso, "pode", lambda c: c in permissoes)
    return (entrar, *ids)


def test_cada_vendedor_ve_os_seus(base, perfis):
    entrar, ana, bruno = perfis
    entrar(ana, "pedidos.ver", "pedidos.criar", "pedidos.confirmar")
    dela = pedido(base)
    entrar(bruno, "pedidos.ver", "pedidos.criar")
    assert V.listar() == [] and [v["nome"] for v in V.vendedores()] == ["Bruno"]
    with pytest.raises(V.ErroVenda):
        V.obter(dela)
    with pytest.raises(V.ErroVenda):
        pedido(base, vendedor_id=ana)
    dele = pedido(base)
    for acao in (lambda: V.confirmar(dele), lambda: V.cancelar(dele, "x"), lambda: V.excluir(dele), lambda: V.receber(1, HOJE, "Pix")):
        with pytest.raises(acesso.SemPermissao):
            acao()
    entrar(ana, "pedidos.ver", "pedidos.todos", "pedidos.confirmar", "pedidos.criar", "valores.custo")
    assert len(V.listar()) == 2 and V.obter(dele)["eventos"][0]["usuario"] == "Bruno"
    V.definir_meta(ana, "4.000", "5")
    V.salvar({**V.obter(dela), "frete": 10000, "parcelas": V.ajustar_parcelas(V.obter(dela)["parcelas"], 210000)}, dela)
    V.confirmar(dela)
    inicio, fim = HOJE[:8] + "01", HOJE
    a, b = V.desempenho(inicio, fim)
    assert (a["nome"], a["vendas"], a["valor"], a["comissao"], a["atingido"], a["conversao"]) == ("Ana", 1, 210000, 10000, 52.5, 100)
    assert (b["nome"], b["vendas"], b["orcamentos"], b["comissao"]) == ("Bruno", 0, 1, None)


def test_exportar_e_pdf(base, tmp_path):
    from pypdf import PdfReader

    import pedido_pdf
    itens = [item(base), item(base, "locacao", periodos="3", desconto="5%", detalhe="Com <montagem> & operação")]
    itens += [item(base, descricao=f"Item {n}") for n in range(40)]
    total = sum(i["total"] for i in itens)
    pid = pedido(base, *itens, entrega=dia(1), devolucao=dia(4), condicoes="Linha 1\nLinha 2", interna="SEGREDO", parcelas=V.gerar_parcelas(total, 15, HOJE, forma="Boleto"))
    pedido_pdf.gerar(V.obter(pid), tmp_path / "o.pdf")
    paginas = PdfReader(tmp_path / "o.pdf").pages
    texto = "\n".join(p.extract_text() for p in paginas)
    assert len(paginas) > 1 and "Orçamento" in texto and "Com <montagem> & operação" in texto and "SEGREDO" not in texto and "Página 2" in texto
    assert C.reais(total) in texto and "Total" in pedido_pdf.resumo(V.obter(pid))
    exportacao.exportar(V.listar(), str(tmp_path / "p.csv"), V.COLUNAS_EXPORTAR + V.COLUNAS_CUSTO, "Pedidos")
    with open(tmp_path / "p.csv", encoding="utf-8-sig", newline="") as f:
        linha = next(csv.DictReader(f, delimiter=";"))
    assert (linha["Número"], linha["Cliente"], linha["Situação"], linha["Margem"]) == ("00001", "Empresa Exemplo Ltda", "Orçamento", "")


# ------------------------------------------------------------ telas (precisam de tela)
@pytest.fixture
def app(base):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    a = main.App()
    a.update()
    yield a
    a.destroy()


def test_janela_do_pedido(app, base):
    from vendas_janelas import JanelaItem, JanelaPedido
    app.mostrar("vendas")
    aba = app.tela("vendas").pedidos
    j = JanelaPedido(aba, app, V.novo(base["cliente"]))
    app.update()
    i = JanelaItem(j, lambda x: (j.itens.append(x), j._mostrar_itens()))
    i.v_filtro.set("totem")
    i.tv.selection_set(next(n for n in i.tv.get_children() if i.tv.set(n, "descricao") == "Totem"))
    app.update()
    assert i.v["preco"].get() == "1.000,00" and "1.000,00" in i.lb_total.cget("text") and not i.w["periodos"].winfo_ismapped()
    i.v["quantidade"].set("3")
    i.confirmar(continuar=True)
    i.v["descricao"].set("Mão de obra")
    i.v["preco"].set("500")
    i.confirmar()
    assert [(x["descricao"], x["custo"], x["produto_id"]) for x in j.itens] == [("Totem", 60000, base["totem"]), ("Mão de obra", None, None)]
    j.v["desconto"].set("10%")
    j.v["frete"].set("50")
    assert j.lb_total.cget("text") == "R$ 3.200,00" and "sem custo" in j.lb_margem.cget("text") and j.parcelas[0]["valor"] == 320000
    j.g["vezes"].set("3")
    j.gerar()
    j.v["frete"].set("80")
    assert sum(x["valor"] for x in j.parcelas) == 323000 and len(j.parcelas) == 3
    j.confirmar()
    p = V.obter(j.salvo_id)
    assert (p["total"], p["desconto_pct"], p["frete"], len(p["itens"])) == (323000, 1000, 8000, 2)
    V.confirmar(p["id"])
    V.concluir(p["id"])
    j = JanelaPedido(aba, app, V.obter(p["id"]))
    app.update()
    assert j.bt.cget("text") == "Fechar" and j.bt_cliente.instate(["disabled"])
    j.fechar()


def test_abas_e_botoes(app, base, monkeypatch):
    import vendas
    pid = pedido(base, parcelas=V.gerar_parcelas(200000, 2, dia(-3)))
    app.mostrar("vendas")
    tela = app.tela("vendas")
    aba = tela.pedidos
    aba.escolher(pid)
    app.update()
    assert aba.bt_passo.cget("text") == "Confirmar pedido" and aba.bt_receber.instate(["disabled"])
    monkeypatch.setattr(vendas.E, "confirmar", lambda *a: True)
    aba.avancar()
    app.update()
    assert aba.bt_passo.cget("text") == "Iniciar" and aba.bt_receber.instate(["!disabled"]) and "alerta" in aba.tv.item(str(pid), "tags")
    rec = tela.recebimentos
    assert len(rec.visiveis) == 2
    rec.v_estado.set("Vencidas")
    assert [r["parcela"] for r in rec.visiveis] == ["1 de 2"]
    aba.v_situacao.set("Cancelados")
    assert aba.visiveis == []
    tela.vendedores.recarregar()
    assert [(r["nome"], r["vendas"]) for r in tela.vendedores.visiveis] == [("Sem vendedor", 1)]


def test_perfis_de_verdade(app, base):
    """Com os perfis que vêm no programa: o Vendedor trabalha os pedidos dele, o Operador recebe e não cria."""
    senha = "segredo-123"
    acesso.criar_administrador({"nome": "Ana Admin", "login": "ana"}, senha, senha)
    for login, perfil in (("rui", 3), ("lia", 4)):
        acesso.salvar({"nome": login.title(), "login": login, "perfil_id": perfil}, senha="provisoria1", confirmacao="provisoria1")
        acesso.entrar(login, "provisoria1")
        acesso.trocar_senha("provisoria1", senha, senha)
        acesso.entrar("ana", senha)
    da_ana = pedido(base)

    def tela(login):
        app.trocar_usuario()
        app.entrada.v["login"].set(login)
        app.entrada.v["senha"].set(senha)
        app.entrada.bt.invoke()
        app.update()
        app.mostrar("vendas")
        app.update()
        return app.tela("vendas")
    t = tela("rui")
    assert t.pedidos.visiveis == [] and t.bt_novo.instate(["!disabled"]) and not t.pedidos.bt_exportar.winfo_manager()
    with pytest.raises(acesso.SemPermissao):
        t.pedidos.exportar("csv")
    dele = pedido(base)
    assert V.obter(dele)["vendedor"] == "Rui"
    V.confirmar(dele)
    with pytest.raises(acesso.SemPermissao):
        V.cancelar(dele, "x")
    t = tela("lia")
    assert {r["id"] for r in t.pedidos.visiveis} == {da_ana, dele} and t.bt_novo.instate(["disabled"])
    V.receber(V.obter(dele)["parcelas"][0]["id"], HOJE, "Pix")
    app.mostrar("clientes")
    app.update()
    assert not app.tela("clientes").bt_pedido.winfo_manager()


# ------------------------------------------------------------ envio por WhatsApp (servidor falso em 127.0.0.1)
@pytest.fixture
def zap(base, evolution, cofre_falso):
    import whatsapp_dados as D
    clientes_dados.salvar({"tipo": "J", "nome": "Empresa Exemplo Ltda", "contato": "Rita Exemplo", "celular": "65 99999-0001"}, base["cliente"])
    evolution.instancias["Teste"] = "open"
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar(ativo="1")
    return evolution


def esperar(app, pronto):
    import time
    fim = time.time() + 10
    while not pronto() and time.time() < fim:
        app.update()
        time.sleep(.02)
    assert pronto()


def test_botao_do_whatsapp(app, base, zap, internet):
    import conexao
    import whatsapp_dados as D
    pid = pedido(base)
    app.mostrar("vendas")
    aba = app.tela("vendas").pedidos
    assert aba.bt_zap.instate(["disabled"])                                 # nada selecionado
    aba.escolher(pid)
    esperar(app, lambda: aba.bt_zap.instate(["!disabled"]))                 # a consulta feita ao abrir a tela respondeu
    internet[0] = conexao.SEM_INTERNET
    app.internet.conferir()
    esperar(app, lambda: aba.bt_zap.instate(["disabled"]))
    assert "sem internet" in aba.motivo_whatsapp(aba.atual())
    internet[0] = conexao.SEM_GOOGLE                                        # o Google não importa para o WhatsApp
    app.internet.conferir()
    esperar(app, lambda: aba.bt_zap.instate(["!disabled"]))
    D.salvar(url="")
    aba._estado()
    assert aba.bt_zap.instate(["disabled"]) and "Configure" in aba.motivo_whatsapp(aba.atual())


def test_envia_o_pdf(app, base, zap):
    import base64

    import permissoes
    import whatsapp_dados as D
    from vendas_janelas import JanelaEnviar
    pid = pedido(base, interna="SEGREDO")
    app.mostrar("vendas")
    aba = app.tela("vendas").pedidos
    j = JanelaEnviar(aba, V.obter(pid))
    assert j.ler("numero") == "(65) 99999-0001" and "Olá, Rita!" in j.ler("texto") and "orçamento 00001" in j.ler("texto")
    j.bt.invoke()
    j.destroy()
    assert j.winfo_exists()                                                 # não fecha no meio do envio
    esperar(app, lambda: not j.winfo_exists())
    corpo = next(c for _, caminho, c in zap.pedidos if "sendMedia" in caminho)
    assert (corpo["number"], corpo["mediatype"], corpo["mimetype"]) == ("5565999990001", "document", "application/pdf")
    assert corpo["fileName"] == "Orcamento_00001_empresa_exemplo_ltda.pdf" and base64.b64decode(corpo["media"]).startswith(b"%PDF")
    assert j.mudou and V.obter(pid)["eventos"][0]["titulo"] == "Enviado por WhatsApp" and D.historico()[0]["lead"] == "Empresa Exemplo Ltda"
    permissoes.registrar(["5565999990001"], permissoes.NAO_QUER)
    with pytest.raises(D.ErroEvolution, match="não receber"):
        D.registrar_envio("5565999990001", "oi", pedido_id=pid, documento="x.pdf")


def test_falha_e_reenvio(app, base, zap, monkeypatch):
    import vendas_janelas
    import whatsapp
    import whatsapp_dados as D
    pid, erros = pedido(base), []
    monkeypatch.setattr(vendas_janelas.E, "erro", lambda pai, texto, titulo: erros.append(texto))
    zap.resposta_envio = 400, {"response": {"message": [{"exists": False}]}}
    app.mostrar("vendas")
    j = vendas_janelas.JanelaEnviar(app.tela("vendas").pedidos, V.obter(pid))
    j.bt.invoke()
    esperar(app, lambda: erros)
    assert "não tem WhatsApp" in erros[0] and j.winfo_exists() and j.bt.instate(["!disabled"])
    assert not any(e["titulo"] == "Enviado por WhatsApp" for e in V.obter(pid)["eventos"])
    j.destroy()
    zap.resposta_envio, fim = (201, {}), []
    whatsapp.enviar(app, D.registrar_reenvio(D.do_pedido(pid)[0]["id"]), fim.append)
    esperar(app, lambda: fim)
    assert fim == [""] and zap.pedidos[-1][2]["mediatype"] == "document"
