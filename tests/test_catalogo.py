"""Cadastro de produtos e serviços e a ligação dos serviços com o funil."""
import csv
import sqlite3
import tkinter as tk

import pytest

import backup
import catalogo_dados as C
import database
import exportacao
import funil_dados as F
import leads
import marketing_dados as M
import paths

P, S = C.PRODUTOS, C.SERVICOS


def produto(**extra):
    return {"nome": "Totem 43", "finalidade": "ambos", "custo": "4.000,00", "preco": "5.000", "preco_locacao": "350,5", **extra}


def um_lead():
    leads.salvar_busca({"tipo": "lojas", "uf": "MT", "cidade": "Cuiabá"}, [{"place_id": "x1", "title": "Loja Exemplo"}], "Concluída", "", 1)
    return leads.listar()[0]["id"]


def test_formatos():
    assert [C.moeda(v) for v in (None, 0, 5, 150000, 123456789)] == ["", "0,00", "0,05", "1.500,00", "1.234.567,89"]
    assert [C.quantidade(C.ler_quantidade(t)) for t in ("", "0", "12,5", "1.200", "1200", "0,125")] == ["", "0", "12,5", "1.200", "1.200", "0,125"]
    assert C.margem(4000, 5000) == (1000, 20) and C.margem(None, 5000) is None and C.margem(1, 0) is None
    assert C.mostrar_margem(6000, 5000) == "-20,0%"
    for ruim in ("-1", "1.5", "abc", "1,2345"):
        with pytest.raises(C.ErroCatalogo):
            C.ler_quantidade(ruim)


def test_codigos_fiscais():
    assert C.normalizar_ncm("85285900") == C.normalizar_ncm("8528.59.00") == "8528.59.00"
    assert [C.normalizar_item_servico(t) for t in ("1701", "17.01.01", "")] == ["17.01", "17.01.01", ""]
    assert C.normalizar_barras("4006381333931") == "4006381333931" and C.normalizar_barras("96385074") == "96385074"
    for funcao, ruim in ((C.normalizar_ncm, "852859"), (C.normalizar_item_servico, "1.1"), (C.normalizar_barras, "4006381333932"),
                         (C.normalizar_barras, "123")):
        with pytest.raises(C.ErroCatalogo):
            funcao(ruim)


def test_produto(banco):
    a = P.salvar(produto(estoque="2", estoque_minimo="2", ncm="85285900"))
    r = P.obter(a)
    assert (r["codigo"], r["preco"], r["preco_locacao"], r["locacao_texto"], r["margem"], r["estoque_baixo"]) == (
        "P0001", 500000, 35050, "R$ 350,50 / diária", "20,0%", True)
    b = P.salvar(produto(nome="Cabo", finalidade="venda", codigo="cb-1", preco="", periodo_locacao="Mês"))
    r = P.obter(b)
    assert (r["codigo"], r["preco_locacao"], r["periodo_locacao"], r["sem_preco"], r["estoque_baixo"]) == ("CB-1", None, "", True, False)
    for repetido in ({"nome": "totem 43"}, {"nome": "Outro", "codigo": "p0001"}):
        with pytest.raises(C.ErroCatalogo):
            P.salvar(produto(**repetido))
    assert P.salvar(produto(nome="Totem 55", codigo=""), a) == a and P.obter(a)["codigo"] == "P0001"        # o código não se perde
    assert P.copia(P.obter(a))["nome"] == "Totem 55 (cópia)" and P.proximo_codigo() == "P0002"
    P.mudar_situacao(a, False)
    P.excluir(b)
    assert [(x["nome"], x["situacao"]) for x in P.listar()] == [("Totem 55", "Inativo")]
    with pytest.raises(C.ErroCatalogo):
        P.salvar(produto(), b)


def test_erros_juntos(banco):
    with pytest.raises(C.ErroCatalogo) as erro:
        P.salvar({"nome": " ", "custo": "x", "preco": "-1", "estoque": "z", "ncm": "1", "codigo_barras": "1"})
    assert len(str(erro.value).splitlines()) == 6 and P.listar() == []


def test_banco_novo_traz_os_servicos_sem_preco(banco):
    r = S.listar()
    assert len(r) == 13 and all(x["preco"] is None and x["custo"] is None and x["no_funil"] for x in r)
    assert {"Site", "Perfil no Google", "Painel de LED", "Sistema AtivaSGA"} <= {x["nome"] for x in r}
    assert P.listar() == [] and S.proximo_codigo() == "S0014"


def test_lista_do_funil_passa_para_o_cadastro(tmp_path, monkeypatch):
    monkeypatch.setenv("ATIVABUSCALEADS_DADOS", str(tmp_path / "data"))
    con = sqlite3.connect(paths.banco())
    for n in range(1, 9):
        con.executescript(database.MIGRACOES[n])
    con.execute("INSERT INTO configuracoes VALUES ('funil_servicos', ?)", ("Site\nManutenção\nsite\npainel de led",))
    con.execute("PRAGMA user_version = 8")
    con.commit()
    con.close()
    try:
        database.inicializar()
        nomes = [x["nome"] for x in S.listar()]
        assert len(nomes) == 12 and {"Site", "Manutenção", "painel de led"} <= set(nomes) and "Perfil no Google" not in nomes
        assert database.obter_config("funil_servicos") == "" and F.servicos() == nomes
    finally:
        database.fechar()


def test_servico_e_funil(banco):
    lead = um_lead()
    assert F.servico_sugerido() == ""
    site = next(x for x in S.listar() if x["nome"] == "Site")
    F.adicionar([lead], "Site", F.daqui_a(0), 5)
    assert F.servico_sugerido() == "Site"
    S.salvar({**site, "custo": "", "preco": "1.000", "nome": "Site institucional"}, site["id"])
    aberta = F.abertas()[0]
    assert aberta["servico"] == "Site institucional" and "Site institucional" in F.servicos() and "Site institucional" in M.servicos()
    F.ganhar(aberta["id"], "Site institucional", 100000, F.date.today().isoformat(), "Rever", F.daqui_a(30))
    S.salvar({**site, "nome": "Portal", "no_funil": 1}, site["id"])
    assert F.encerradas()[0]["servico"] == "Site institucional"             # a venda guarda o nome da época
    S.salvar({**site, "nome": "Portal", "no_funil": 0}, site["id"])
    assert "Portal" not in F.servicos() and F.servico_sugerido() == ""
    S.mudar_situacao(next(x for x in S.listar() if x["nome"] == "Sonorização")["id"], False)
    assert "Sonorização" not in F.servicos()


def test_exportar_e_backup(banco, tmp_path):
    from openpyxl import load_workbook
    P.salvar(produto(estoque="12,5", observacao="=1+1"))
    exportacao.exportar(P.listar(), str(tmp_path / "p.csv"), P.COLUNAS_EXPORTAR, "Produtos")
    with open(tmp_path / "p.csv", encoding="utf-8-sig", newline="") as f:
        linha = next(csv.DictReader(f, delimiter=";"))
    assert (linha["Preço de locação (R$)"], linha["Estoque"], linha["Observação"]) == ("350,5", "12,5", "'=1+1")
    exportacao.exportar(S.listar(), str(tmp_path / "s.xlsx"), S.COLUNAS_EXPORTAR, "Serviços")
    assert load_workbook(tmp_path / "s.xlsx").active.max_row == 14
    pacote = backup.exportar(backup.fotografar(), str(tmp_path))["caminho"]
    P.excluir(P.listar()[0]["id"])
    backup.importar(backup.abrir(pacote))
    assert [r["nome"] for r in P.listar()] == ["Totem 43"]


# ------------------------------------------------------------ telas (precisam de tela)
@pytest.fixture
def app(banco):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    a = main.App()
    a.update()
    yield a
    a.destroy()


def test_ficha_do_produto(app, tmp_path, monkeypatch):
    import catalogo
    from PIL import Image
    app.mostrar("produtos")
    tela = app.tela("produtos")
    j = catalogo.FichaProduto(tela, app, P)
    app.update()
    assert not j.w["preco_locacao"].winfo_ismapped() and j.w["preco"].winfo_ismapped()
    j.v["finalidade"].set("locacao")
    app.update()
    assert j.w["preco_locacao"].winfo_ismapped() and not j.w["preco"].winfo_ismapped()
    j.v["finalidade"].set("ambos")
    for c, v in (("nome", "Totem"), ("custo", "100"), ("preco", "80"), ("preco_locacao", "10")):
        j.v[c].set(v)
    assert "Prejuízo de R$ 20,00" in j.lb_margem.cget("text")
    j.v["preco"].set("200")
    assert "50,0%" in j.lb_margem.cget("text")
    Image.new("RGB", (50, 30), "red").save(tmp_path / "f.png")
    monkeypatch.setattr(catalogo.filedialog, "askopenfilename", lambda **k: str(tmp_path / "f.png"))
    j.escolher_foto()
    j.tx["descricao"].insert("1.0", "Tela touch")
    j.confirmar()
    r = P.obter(j.salvo_id)
    assert r["foto"].endswith(".jpg") and r["descricao"] == "Tela touch" and r["preco_locacao"] == 1000
    P.salvar(produto(nome="Cabo", finalidade="venda", custo="", preco="", categoria="Acessórios"))
    tela.ao_mostrar()
    tela._ordenar("preco_reais")
    assert [x["nome"] for x in tela.visiveis] == ["Totem", "Cabo"]          # sem preço fica no fim
    tela._ordenar("preco_reais")
    assert [x["nome"] for x in tela.visiveis] == ["Totem", "Cabo"]
    tela.v_filtro.set("Sem preço")
    assert [x["nome"] for x in tela.visiveis] == ["Cabo"]
    tela.v_filtro.set("Ativos")
    tela.v_categoria.set("Acessórios")
    assert [x["nome"] for x in tela.visiveis] == ["Cabo"]


def test_ficha_do_servico_abre_e_salva_igual(app):
    import catalogo
    app.mostrar("servicos")
    antes = next(x for x in S.listar() if x["nome"] == "Painel de LED")
    j = catalogo.FichaServico(app.tela("servicos"), app, S, antes)
    j.confirmar()
    depois = S.obter(antes["id"])
    assert {k: v for k, v in depois.items() if k != "atualizado_em"} == {k: v for k, v in antes.items() if k != "atualizado_em"}
