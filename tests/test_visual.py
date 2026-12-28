"""Arquivos do visual, fontes e janelas de aviso. As janelas precisam de tela: sem ela, são ignoradas."""
import tkinter as tk

import pytest

import dialogos
import estilo as E
import fontes
import paths


def test_arquivos_do_visual():
    pasta = paths.ASSETS / "fontes"
    for nome in (*fontes.ARQUIVOS, "LICENCA-Barlow.txt", "LICENCA-SourceSans3.txt"):
        assert (pasta / nome).stat().st_size
    for nome in ("marca.png", "icone.png", "icone.ico"):
        assert (paths.ASSETS / nome).stat().st_size


@pytest.fixture
def janela():
    try:
        app = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    E.aplicar_estilo(app)
    app.update()
    yield app
    app.destroy()


def _ao_abrir(app, agir):
    def procurar():
        aberta = next((j for j in app.winfo_children() if isinstance(j, dialogos.Dialogo) and j.winfo_viewable()), None)
        agir(aberta) if aberta else app.after(30, procurar)
    app.after(30, procurar)


def _botao(texto):
    return lambda d: next(b for b in d.botoes.values() if b.cget("text") == texto).invoke()


def test_respostas_dos_dialogos(janela):
    for funcao, agir, resposta in (
            (dialogos.askyesno, _botao("Sim"), True), (dialogos.askyesno, _botao("Não"), False),
            (dialogos.askyesno, lambda d: d.destroy(), False),
            (dialogos.askyesnocancel, _botao("Não"), False), (dialogos.askyesnocancel, _botao("Cancelar"), None),
            (dialogos.askyesnocancel, lambda d: d.destroy(), None),
            (dialogos.showerror, _botao("OK"), "ok")):
        _ao_abrir(janela, agir)
        assert funcao("Título", "Mensagem", parent=janela) is resposta or resposta == "ok"


def test_pedir_texto(janela):
    def digitar(d):
        d.campo.delete(0, "end")
        d.campo.insert(0, "Nova")
        _botao("Continuar")(d)
    _ao_abrir(janela, digitar)
    assert dialogos.pedir_texto("Renomear", "Nome", "Antiga", parent=janela) == "Nova"
    _ao_abrir(janela, _botao("Cancelar"))
    assert dialogos.pedir_texto("Renomear", "Nome", "Antiga", parent=janela) is None
