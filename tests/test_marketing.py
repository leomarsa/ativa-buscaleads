import sqlite3
from datetime import datetime

import pytest
from PIL import Image

import arte
import database
import disparos as C
import emitente
import imagens
import marketing_dados as M
import marketing_textos as T

LEAD = {"nome": "Farmácia Central", "cidade": "Cuiabá", "categoria": "Farmácia"}


@pytest.fixture
def pronto(banco):
    emitente.salvar({"nome_fantasia": "Ativa", "telefone": "(65) 0000-0000", "site": "https://www.exemplo.com.br/"})
    M.preparar()
    return banco


def test_conjunto_pronto_entra_uma_vez_e_exclusao_vale(pronto):
    materiais, saudacoes = M.listar(M.MATERIAL), M.listar(M.SAUDACAO)
    assert (len(materiais), len(saudacoes)) == (len(T.MATERIAIS), len(T.SAUDACOES))
    for m in materiais:
        assert imagens.existe(m["imagem"])
        C.validar_mensagem(M.nova_campanha(m))
    assert {m["figura"] for m in materiais} == set(arte.FIGURAS)
    for m in saudacoes:
        texto = M.montar_saudacao(m["texto"], LEAD, datetime(2026, 1, 5, 9))
        assert texto.startswith("Bom dia! Aqui é da Ativa. ") and "{" not in texto and M.oferece_saida(texto)
    M.excluir(materiais[0]["id"])
    M.preparar()
    assert len(M.listar(M.MATERIAL)) == len(materiais) - 1


def test_arte_acompanha_o_emitente(pronto):
    proprio = M.salvar_material({"nome": "Folheto", "texto": "Oi", "imagem": M.listar(M.MATERIAL)[0]["imagem"]})
    antes = {m["id"]: m["imagem"] for m in M.listar(M.MATERIAL)}
    M.preparar()
    assert {m["id"]: m["imagem"] for m in M.listar(M.MATERIAL)} == antes
    emitente.salvar({"nome_fantasia": "Ativa", "telefone": "(65) 1111-1111"})
    M.preparar()
    depois = {m["id"]: m["imagem"] for m in M.listar(M.MATERIAL)}
    assert [i for i in antes if antes[i] == depois[i]] == [proprio]


def test_material(pronto, tmp_path):
    foto = tmp_path / "foto.png"
    Image.new("RGB", (900, 300), "blue").save(foto)
    novo = {"nome": " Painel  novo ", "servico": "LED", "texto": "Oi, {nome}", "chamada": "Sua marca", "apoio": "", "figura": "Totens",
            "cor": "Marfim", "foto": imagens.guardar(foto)}
    m = M.obter(M.salvar_material(novo))
    assert m["nome"] == "Painel novo"
    with Image.open(imagens.caminho(m["imagem"])) as img:
        assert img.size == (1080, 1080) and img.getpixel((540, 200))[2] > 200
    copia = M.obter(M.duplicar(M.duplicar(m["id"])))
    assert copia["nome"].startswith("Painel novo") and copia["imagem"] == m["imagem"]
    for mudanca in ({"nome": ""}, {"nome": "painel NOVO"}, {"texto": " "}, {"texto": "{empresa}"}, {"servico": ""}, {"chamada": "x" * 61},
                    {"chamada": "x" * 60}):
        with pytest.raises(ValueError):
            M.salvar_material({**novo, "nome": "Outro", **mudanca})
    texto = M.obter(M.salvar_material({"nome": "Só texto", "texto": "Oi"}))
    assert texto["imagem"] == "" and texto["uso"] == M.MATERIAL


def test_salvar_pela_campanha(pronto):
    m = next(m for m in M.listar(M.MATERIAL) if m["figura"] == "Som")
    C.salvar_modelo(m["nome"], "Outro texto", m["imagem"])
    assert M.obter(m["id"])["chamada"] == m["chamada"]
    C.salvar_modelo(m["nome"], "Outro texto", "")
    assert (M.obter(m["id"])["chamada"], M.obter(m["id"])["imagem"]) == ("", "")
    s = M.listar(M.SAUDACAO)[0]
    C.salvar_modelo(s["nome"], "Material com o nome de uma saudação", "")
    assert M.obter(s["id"]) == s and s["nome"] not in [x["nome"] for x in C.modelos() if x["id"] == s["id"]]


def test_saudacao(banco):
    assert [M.periodo(h) for h in (0, 5, 11, 12, 17, 18, 23)] == ["Boa noite", "Bom dia", "Bom dia", "Boa tarde", "Boa tarde",
                                                                  "Boa noite", "Boa noite"]
    with pytest.raises(ValueError, match="Emitente"):
        M.montar_saudacao("Aqui é da {empresa}", LEAD)
    with pytest.raises(ValueError, match="categoria"):
        M.montar_saudacao("{categoria}", {**LEAD, "categoria": ""})
    with pytest.raises(ValueError, match="valor"):
        M.salvar_saudacao({"nome": "A", "texto": "{valor}"})
    assert M.montar_saudacao(" Oi, {nome} ", {**LEAD, "nome": r"A\1 {cidade}"}) == r"Oi, A\1 {cidade}"
    assert not M.oferece_saida("pode sair") and M.oferece_saida(M.PEDIDO_SAIR)
    assert M.obter(M.salvar_saudacao({"nome": "A", "texto": "Oi", "imagem": "x"}))["imagem"] == ""


def test_modelos_antigos_continuam(tmp_path, monkeypatch):
    monkeypatch.setenv("ATIVABUSCALEADS_DADOS", str(tmp_path))
    con = sqlite3.connect(tmp_path / "ativabuscaleads.db")
    for n in range(1, 7):
        con.executescript(database.MIGRACOES[n])
    con.execute("INSERT INTO modelos (id, nome, texto) VALUES (5, 'Natal', 'Oi')")
    con.execute("PRAGMA user_version = 6")
    con.commit()
    con.close()
    try:
        assert [(m["id"], m["nome"], m["texto"], m["uso"]) for m in C.modelos()] == [(5, "Natal", "Oi", "campanha")]
    finally:
        database.fechar()


# ------------------------------------------------------------ telas: sem monitor, são ignorados
@pytest.fixture
def app(banco):
    import tkinter as tk
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import leads
    import main
    from conftest import EMPRESAS
    emitente.salvar({"nome_fantasia": "Ativa"})
    leads.salvar_busca({"tipo": "Farmácias", "uf": "MT", "cidade": "Cuiabá"}, [dict(EMPRESAS[0])], "Concluída", "", 1)
    a = main.App()
    a.mostrar("marketing")
    a.update()
    yield a
    a.destroy()


def _esperar(app, pronto):
    import time
    fim = time.time() + 5
    while not pronto() and time.time() < fim:
        app.update()
        time.sleep(.01)
    assert pronto()


def test_primeiro_contato_com_saudacao(app, evolution, cofre_falso, monkeypatch):
    import estilo as E
    import leads
    import whatsapp
    import whatsapp_dados as D
    evolution.instancias["Teste"] = "open"
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar(ativo="1")
    monkeypatch.setattr(E, "confirmar", lambda *a: True)
    monkeypatch.setattr(E, "erro", lambda pai, texto, *a: pytest.fail(texto))
    j = whatsapp.JanelaMensagem(app, app, leads.listar()[0], convite=True)
    j.cb.set("Clínicas e locais com fila")
    j._usar_saudacao()
    j.enviar()
    _esperar(app, lambda: D.enviadas_hoje() == 1 and not j.winfo_exists())
    corpo = next(p[2] for p in evolution.pedidos if "sendText" in p[1])
    assert "Aqui é da Ativa. Encontramos o contato da Farmácia Central" in corpo["text"] and "{" not in corpo["text"]


def test_telas_do_marketing(app, monkeypatch, tmp_path):
    import estilo as E
    import marketing
    monkeypatch.setattr(E, "confirmar", lambda *a: True)
    t = app.tela("marketing")
    aba = t.materiais
    monkeypatch.setattr(marketing.filedialog, "asksaveasfilename", lambda **k: str(tmp_path / "arte.jpg"))
    aba.salvar_imagem()
    assert (tmp_path / "arte.jpg").stat().st_size > 10_000

    j = marketing.JanelaMaterial(aba, dict(M.VAZIO))
    j.en_nome.insert(0, "Promoção")
    j.cb_servico.set("Totens")
    j.v["chamada"].set("Fale com a gente")
    j.tx.insert("1.0", "Olá, {nome}")
    j.salvar()
    aba.atualizar(j.salvo)
    assert aba.atual()["nome"] == "Promoção" and imagens.existe(aba.atual()["imagem"])
    aba.excluir()
    assert M.obter(j.salvo) is None and aba.atual()

    j = marketing.JanelaSaudacao(t.saudacoes, {**M.VAZIO, "nome": "Curta"})
    j.tx.delete("1.0", "end")
    j.tx.insert("1.0", "Oi, {nome}")
    j.salvar()
    assert M.obter(j.salvo)["texto"] == "Oi, {nome}\n\n" + M.PEDIDO_SAIR
