"""Indicador de internet da tela Buscar leads."""
import time
import tkinter as tk
from types import SimpleNamespace

import pytest
import requests

import conexao

consultar = conexao.verificar           # a de verdade, antes de o conftest trocar


@pytest.mark.parametrize("google, outra, esperado", [
    (204, None, conexao.CONECTADA),
    (None, "Microsoft Connect Test", conexao.SEM_GOOGLE),
    (503, "Microsoft Connect Test", conexao.SEM_GOOGLE),
    (None, None, conexao.SEM_INTERNET),
    (302, "<html>Entre na rede do hotel</html>", conexao.SEM_INTERNET),       # rede que pede login
])
def test_verificar(monkeypatch, google, outra, esperado):
    def get(url, **kw):
        valor = google if url == conexao.GOOGLE else outra
        if valor is None:
            raise requests.ConnectionError
        return SimpleNamespace(status_code=valor, text="") if url == conexao.GOOGLE else SimpleNamespace(status_code=200, text=valor)
    monkeypatch.setattr(conexao.requests, "get", get)
    assert consultar() == esperado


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


def esperar(app, condicao, limite=20):
    fim = time.monotonic() + limite
    while not condicao():
        assert time.monotonic() < fim, "demorou demais"
        app.update()
        time.sleep(0.02)


def test_indicador_acompanha_a_internet(app, internet, monkeypatch):
    monkeypatch.setattr(conexao, "INTERVALO", 0.1)
    monkeypatch.setattr(conexao, "INTERVALO_SEM", 0.1)
    i, texto = app.internet, app.tela("buscar").indicador.texto
    app.update()
    assert i.estado == "" and i.tarefa is None                  # só consulta com a tela aberta
    app.mostrar("buscar")
    for estado in (conexao.CONECTADA, conexao.SEM_INTERNET, conexao.SEM_GOOGLE, conexao.CONECTADA):
        internet[0] = estado
        esperar(app, lambda: i.estado == estado)
        assert texto.cget("text") == conexao.VISUAL[estado][0]
    assert i.ligada
    app.mostrar("fornecedores")
    esperar(app, lambda: i.tarefa is None)
    internet[0] = conexao.SEM_INTERNET
    fim = time.monotonic() + 0.6
    while time.monotonic() < fim:
        app.update()
    assert i.estado == conexao.CONECTADA                        # fora da vista, não consulta


def test_sem_internet_a_busca_nao_comeca(app, internet, motor, monkeypatch):
    import telas
    avisos = []
    monkeypatch.setattr(telas.E, "erro", lambda pai, texto, *a: avisos.append(texto))
    internet[0] = conexao.SEM_INTERNET
    t = app.tela("buscar")
    app.mostrar("buscar")
    esperar(app, lambda: app.internet.estado == conexao.SEM_INTERNET)
    t.v_tipo.set("farmácias")
    t.buscar()
    esperar(app, lambda: avisos)
    assert "sem internet" in avisos[0] and not t.buscando and t.bt_buscar.instate(["!disabled"])
    internet[0] = conexao.CONECTADA                             # voltou: o próprio clique percebe
    t.buscar()
    esperar(app, lambda: t.buscando)
    esperar(app, lambda: not t.buscando, 60)
    assert len(avisos) == 1


def test_outra_tela_acompanha(app, internet):
    quadro, vistos = tk.Frame(app), []
    app.internet.acompanhar(quadro, vistos.append)
    app.internet.conferir(vistos.append)
    esperar(app, lambda: len(vistos) == 3)
    assert vistos == ["", conexao.CONECTADA, conexao.CONECTADA]
    quadro.destroy()
    app.internet.conferir()
    esperar(app, lambda: app.internet.tarefa is None)
    assert len(vistos) == 3
