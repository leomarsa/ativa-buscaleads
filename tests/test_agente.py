import os
import subprocess
import sys
import time
import tkinter as tk
import xml.dom.minidom
from datetime import datetime, timedelta

import pytest

import agendador
import agente
import agente_dados as A
import busca
import campanhas_dados as L
import database
import leads
import paths
from conftest import EMPRESAS

SEG = datetime(2026, 12, 28, 7, 0)          # uma segunda-feira
AS_8 = SEG.replace(hour=8)


def dados(**k):
    return {"nome": "", "parametros": busca.Parametros("farmácias", "MT", "Cuiabá"), "montar_lista": True, "lista": "Farmácias",
            "repetir": A.SEMANAL, "dias": "03", "hora": "8", "data": "", **k}


def resultado(*n, situacao="Concluída", mensagem=""):
    return busca.Resultado([dict(EMPRESAS[0], place_id=f"x{i}", title=f"Empresa {i}", phone=f"(65) 3322-11{i:02d}") for i in n], situacao, mensagem)


# ------------------------------------------------------------ agenda
def test_proximo_horario():
    t = {"repetir": A.SEMANAL, "dias": "03", "hora": "08:00", "data": ""}
    assert A.proxima(t, SEG) == AS_8
    assert A.proxima(t, AS_8) == datetime(2026, 12, 31, 8)                      # quinta
    assert A.proxima({**t, "dias": "0"}, AS_8) == datetime(2027, 1, 4, 8)       # uma semana depois, no outro ano
    assert A.proxima({**t, "repetir": A.DIARIA}, AS_8) == datetime(2026, 12, 29, 8)
    uma = {**t, "repetir": A.UMA, "data": "2026-12-28"}
    assert A.proxima(uma, SEG) == AS_8 and A.proxima(uma, AS_8) is None


def test_agenda_em_palavras():
    t = {"repetir": A.SEMANAL, "hora": "08:00", "data": ""}
    for dias, frase in (("0", "Toda segunda, 08:00"), ("03", "Toda segunda e quinta, 08:00"), ("01234", "Segunda a sexta, 08:00"),
                        ("024", "Toda seg, qua e sex, 08:00"), ("5", "Todo sábado, 08:00"), ("0123456", "Todo dia, 08:00")):
        assert A.quando({**t, "dias": dias}) == frase


def test_hora_digitada():
    assert [A.ler_hora(x) for x in ("8", "8h", "8:30", "8h30", "0830", "18:05")] == ["08:00", "08:00", "08:30", "08:30", "08:30", "18:05"]
    for x in ("", "25", "8:99", "oito"):
        with pytest.raises(ValueError):
            A.ler_hora(x)


# ------------------------------------------------------------ tarefas
def test_salvar_cria_a_lista_uma_vez(banco):
    um = A.obter(A.salvar(dados(), agora=SEG))
    assert (um["nome"], um["lista"], um["proxima"], um["hora"]) == ("Farmácias em Cuiabá", "Farmácias", "2026-12-28 08:00", "08:00")
    A.salvar(dados(nome="Outra", lista=" farmácias "), agora=SEG)
    assert len(L.listas()) == 1
    A.salvar(dados(nome="Mudou", montar_lista=False), um["id"], agora=AS_8)
    t = A.obter(um["id"])
    assert (t["nome"], t["lista_id"], t["proxima"]) == ("Mudou", None, "2026-12-31 08:00") and len(A.listar()) == 2


@pytest.mark.parametrize("erro, mudanca", [
    ("tipo de negócio", {"parametros": busca.Parametros("", "MT", "Cuiabá")}), ("cidade", {"parametros": busca.Parametros("x", "MT", "Nada")}),
    ("dia da semana", {"dias": ""}), ("nome da lista", {"lista": " "}), ("hora", {"hora": "99"}), ("80", {"nome": "x" * 81}),
    ("já passaram", {"repetir": A.UMA, "data": "2026-12-27"})])
def test_dados_invalidos_nao_criam_nada(banco, erro, mudanca):
    with pytest.raises(ValueError, match=erro):
        A.salvar(dados(**mudanca), agora=SEG)
    assert A.listar() == [] and L.listas() == []


def test_pausar_e_ativar_nao_executa_o_que_passou(banco):
    i = A.salvar(dados(), agora=SEG)
    assert A.vencida(SEG) is None and A.vencida(AS_8)["id"] == i
    A.pausar(i)
    assert A.vencida(AS_8) is None and A.situacao(A.listar()[0]) == "Pausada"
    A.ativar(i, AS_8 + timedelta(hours=2))
    assert A.obter(i)["proxima"] == "2026-12-31 08:00"
    uma = A.salvar(dados(repetir=A.UMA, data="2026-12-28"), agora=SEG)
    A.pausar(uma)
    with pytest.raises(ValueError, match="já passou"):
        A.ativar(uma, AS_8)


# ------------------------------------------------------------ execução
def rodar(i, r, agora=AS_8, manual=False):
    t = A.obter(i)
    return A.guardar(t, A.comecar(t, manual, agora), r, 9, agora)


def test_lista_recebe_so_o_que_a_tarefa_ainda_nao_pos(banco):
    i = A.salvar(dados(), agora=SEG)
    lista = A.obter(i)["lista_id"]
    assert rodar(i, resultado(1, 2))["na_lista"] == 2
    L.retirar(lista, [next(e["id"] for e in L.empresas(lista) if e["nome"] == "Empresa 1")])
    d = rodar(i, resultado(1, 2, 3))
    assert (d["encontrados"], d["novos"], d["na_lista"]) == (3, 1, 1)
    assert [e["nome"] for e in L.empresas(lista)] == ["Empresa 2", "Empresa 3"]           # a retirada não volta
    assert A.obter(i)["proxima"] == "2026-12-31 08:00"
    assert [e["situacao"] for e in A.execucoes()] == ["Concluída"] * 2 and len(leads.buscas()) == 2


def test_lista_excluida_ou_busca_cancelada(banco):
    i = A.salvar(dados(), agora=SEG)
    lista = A.obter(i)["lista_id"]
    rodar(i, resultado(1, situacao="Cancelada", mensagem="Busca cancelada."))
    assert L.empresas(lista) == [] and A.obter(i)["tentativas"] == 0
    L.excluir(lista)
    assert A.situacao(A.listar()[0]) == "Sem lista"
    assert "excluída" in rodar(i, resultado(1))["mensagem"] and len(leads.listar()) == 1


def test_falha_tenta_de_novo_duas_vezes(banco):
    i = A.salvar(dados(), agora=SEG)
    agora = AS_8
    for n in range(3):
        t = A.vencida(agora)
        assert t["id"] == i
        A.terminar(A.comecar(t, False, agora), A.FALHOU, "Sem internet.", agora)
        agora += timedelta(minutes=15)
    assert A.vencida(agora) is None and A.obter(i)["proxima"] == "2026-12-31 08:00"
    assert [e["mensagem"] for e in A.execucoes()] == ["Sem internet. Fica para o próximo horário."] + ["Sem internet. O Copiloto vai tentar de novo."] * 2
    A.terminar(A.comecar(A.obter(i), True, agora), A.FALHOU, "Sem internet.", agora)      # à mão não repete
    assert A.vencida(agora + timedelta(hours=1)) is None


def test_queda_do_programa(banco):
    i = A.salvar(dados(repetir=A.UMA, data="2026-12-28"), agora=SEG)
    A.comecar(A.obter(i), False, AS_8)
    assert A.situacao(A.listar()[0]) == A.EXECUTANDO
    A.recuperar(AS_8 + timedelta(hours=3))
    assert A.vencida(AS_8 + timedelta(hours=3))["id"] == i
    assert A.execucoes()[0]["situacao"] == A.INTERROMPIDA


def test_excluir_guarda_o_historico(banco):
    i = A.salvar(dados(), agora=SEG)
    rodar(i, resultado(1))
    A.excluir(i)
    assert A.listar() == [] and A.execucoes()[0]["nome"] == "Farmácias em Cuiabá" and len(L.listas()) == 1


# ------------------------------------------------------------ Agendador do Windows e trava
def test_xml_do_agendador(monkeypatch):
    monkeypatch.setenv("USERDOMAIN", "PC")
    monkeypatch.setenv("USERNAME", "Zé & Cia")
    d = xml.dom.minidom.parseString(agendador.xml(AS_8, True).encode("utf-16"))
    campo = {n: d.getElementsByTagName(n)[0].firstChild.data for n in ("StartBoundary", "WakeToRun", "UserId", "Command", "Arguments", "LogonType")}
    assert campo["StartBoundary"] == "2026-12-28T08:00:00" and campo["WakeToRun"] == "true" and campo["UserId"] == "PC\\Zé & Cia"
    assert campo["Arguments"].endswith('main.py" --agente') and campo["LogonType"] == "InteractiveToken"


def test_trava_vale_para_outro_processo(banco):
    codigo = "import paths; print(paths.trancar('agente'))"

    def outro():
        return subprocess.check_output([sys.executable, "-c", codigo], cwd=paths.RAIZ, env=os.environ, text=True).strip()
    assert paths.trancar("agente") and paths.trancar("agente")
    assert outro() == "False"
    paths.destrancar("agente")
    assert outro() == "True"


# ------------------------------------------------------------ telas: sem monitor, são ignorados
@pytest.fixture
def app(banco, monkeypatch):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    chamadas = []
    monkeypatch.setattr(agendador, "DISPONIVEL", True)
    monkeypatch.setattr(agendador, "registrar", lambda quando, acordar: chamadas.append((quando, acordar)))
    monkeypatch.setattr(agendador, "remover", lambda: chamadas.append("remover"))
    a = main.App()
    a.chamadas = chamadas
    a.update()
    yield a
    a.agente.encerrar()
    a.destroy()


def esperar(app, condicao, limite=40):
    fim = time.monotonic() + limite
    while not condicao():
        assert time.monotonic() < fim, "demorou demais"
        app.update()
        time.sleep(.02)


def test_tarefa_no_horario(app, motor):
    i = A.salvar(dados(), agora=SEG)
    app.mostrar("agente")
    app.agente.passo(SEG)
    assert app.agente.executando is None
    app.agente.passo(AS_8)
    assert app.agente.executando["tarefa_id"] == i and app.ocupado()
    with pytest.raises(ValueError):
        app.agente.executar_agora(i)
    esperar(app, lambda: app.agente.executando is None)
    e = A.execucoes()[0]
    assert (e["situacao"], e["encontrados"], e["na_lista"], e["manual"]) == ("Concluída", 3, 2, 0)       # uma não tem telefone
    assert app.mascote.balao is not None and not app.ocupado()
    tela = app.tela("agente")
    tela.tvh.selection_set(str(e["id"]))
    tela.ver_empresas()
    assert app.tela_atual == "buscar"


def test_busca_manual_e_agente_nao_se_misturam(app, motor, monkeypatch):
    import telas
    motor.modo = "lento"
    i = A.salvar(dados(), agora=SEG)
    avisos = []
    monkeypatch.setattr(telas.E, "erro", lambda pai, texto, *a: avisos.append(texto))
    app.agente.executar_agora(i)
    app.tela("buscar").v_tipo.set("farmácias")
    app.tela("buscar").buscar()
    assert "Copiloto" in avisos[0] and not app.tela("buscar").buscando
    app.agente.cancelar()
    esperar(app, lambda: app.agente.executando is None)
    assert A.execucoes()[0]["situacao"] == "Cancelada" and A.obter(i)["proxima"] == "2026-12-28 08:00"
    app.tela("buscar").buscar()
    app.agente.passo(AS_8)                          # espera a busca manual
    assert app.tela("buscar").buscando and app.agente.executando is None
    app.tela("buscar").cancelar()
    esperar(app, lambda: not app.tela("buscar").buscando)


def test_abrir_sozinho_acompanha_a_agenda(app):
    amanha = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    i = A.salvar(dados(repetir=A.UMA, data=amanha))
    app.agente.mudou()
    assert app.chamadas == []                       # desligado por padrão
    tela = app.tela("agente")
    app.mostrar("agente")
    tela.v_abrir.set(True)
    tela._opcoes()
    tela._opcoes()
    assert app.chamadas == [(datetime.strptime(f"{amanha} 08:00", A.FORMATO), False)]
    A.pausar(i)
    app.agente.mudou()
    assert app.chamadas[-1] == "remover"


def test_falha_no_agendador_aparece_na_tela(app, monkeypatch):
    def recusar(*_):
        raise agendador.ErroAgendador("O Windows recusou")
    monkeypatch.setattr(agendador, "registrar", recusar)
    A.salvar(dados(repetir=A.DIARIA))
    app.mostrar("agente")
    app.update()
    app.tela("agente").v_abrir.set(True)
    app.tela("agente")._opcoes()
    assert "recusou" in app.tela("agente").lb_opcoes.cget("text")


def test_janela_da_tarefa(app):
    import agente_tela
    app.mostrar("agente")
    j = agente_tela.JanelaTarefa(app.tela("agente"))
    assert "tipo de negócio" in j.lb_resumo.cget("text")
    j.v["tipo"].set("Clínicas odontológicas")
    assert j.v["lista"].get() == "Clínicas odontológicas em Cuiabá" and "Toda segunda, 08:00" in j.lb_resumo.cget("text")
    j.v["lista"].set("Minha lista")
    j.v["tipo"].set("Padarias")
    assert j.v["lista"].get() == "Minha lista"
    j.v["repetir"].set("Uma vez")
    assert "Uma vez" in j.lb_resumo.cget("text")
    j.confirmar()
    t = A.obter(j.salvo_id)
    assert (t["nome"], t["repetir"], t["lista"]) == ("Padarias em Cuiabá", A.UMA, "Minha lista")
    j = agente_tela.JanelaTarefa(app.tela("agente"), t)
    j.confirmar()
    assert {k: v for k, v in A.obter(t["id"]).items() if k != "criada_em"} == {k: v for k, v in t.items() if k != "criada_em"}


def test_mascote(app):
    m = app.mascote
    app.geometry("1300x850")
    app.update()
    time.sleep(.1)
    app.update()
    assert m.tamanho and not m.desenho.cabeca
    vistos = set()
    for _ in range(3):
        m.clicar()
        vistos.add(m.balao.winfo_children()[1].cget("text"))
    assert len(vistos) == 2                         # a tarefa sugerida e a dica do Dashboard, em rodízio
    m._abrir("funil")
    assert app.tela_atual == "funil" and m.balao is None
    for olhos in ("sorriso", "abertos", "meio", "fechado", "piscada"):
        assert m.desenho.quadro(olhos, (7, 0), 1, 2).height() == m.tamanho + 1
    def cabe():
        """O robô e o balão ficam no canto de baixo, à direita, e o robô não cobre as telas."""
        for _ in range(3):
            app.update()
        assert m.winfo_rootx() + m.winfo_width() > app.winfo_rootx() + app.winfo_width() - 20
        assert m.winfo_rooty() >= app.area.winfo_rooty() + app.area.winfo_height() and m.winfo_height() >= m.tamanho
        assert m.balao.winfo_rootx() + m.balao.winfo_width() <= m.winfo_rootx() and m.balao.winfo_rooty() + m.balao.winfo_height() <= app.winfo_rooty() + app.winfo_height()
    m.clicar()
    cabe()
    app.minsize(1, 1)
    app.geometry("1160x600")
    cabe()
    assert m.desenho.cabeca and m.tamanho
    m.ocultar()
    m.dizer("Oi")
    assert not m.tamanho and m.balao is None and database.obter_config("mascote") == "0"
