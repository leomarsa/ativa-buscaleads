import time
from datetime import datetime, timedelta

import pytest

import agente_dados as A
import boas_vindas as B
import busca
import campanhas_dados as L
import database
import disparos as C
import fila
import leads
import marketing_dados as M
import permissoes as P
import whatsapp_dados as D
from test_agente import app  # noqa: F401
from test_disparos import QUARTA, abrir_fila, esperar, lead, numero, servidor  # noqa: F401

pytestmark = pytest.mark.usefixtures("banco", "cofre_falso")
EU = "5565988880000"


@pytest.fixture
def tarefa(servidor):  # noqa: F811
    M.preparar()
    servidor.com_whatsapp = {numero(n) for n in range(1, 40)}
    i = A.salvar({"nome": "", "parametros": busca.Parametros("farmácias", "MT", "Cuiabá"), "montar_lista": True, "lista": "Farmácias",
                  "repetir": A.DIARIA, "dias": "", "hora": "8", "data": "", "boas_vindas": True, "saudacao_id": M.listar("saudacao")[0]["id"]})
    return i


def rodar(i, *ns):
    t, agora = A.obter(i), datetime.now()
    return A.guardar(t, A.comecar(t, True, agora), busca.Resultado([lead(n) for n in ns], "Concluída", ""), 5, agora)


def pendentes():
    return [b["empresa"] for b in B.listar("Para aprovar")]


def enviar_teste(chegou=True):
    m = D.registrar_envio(EU, "Teste")
    D.concluir_envio(m["id"], fila.transmitir(D.cliente(), m))
    if chegou:
        B.registrar_teste(m["id"])


def aprovar(f, janela, n=99):
    r = []
    f.aprovar_boas_vindas([b["id"] for b in B.listar("Para aprovar")][:n], lambda *a: r.append(a))
    esperar(f, janela)
    return r[0]


def andar(f, janela, vezes=1, agora=QUARTA):
    for n in range(vezes):
        with database.conexao() as con:         # o relógio do teste é outro: recua os envios já feitos
            con.execute("UPDATE boas_vindas SET enviada_em = datetime(enviada_em, '-10 minutes') WHERE enviada_em <> ''")
        f._nao_antes = datetime.min
        f.passo(agora + timedelta(minutes=10 * n))
        esperar(f, janela)


def para_empresas(servidor):  # noqa: F811
    return [c["number"] for _, p, c in servidor.pedidos if "/send" in p and c["number"] != EU]


@pytest.fixture(autouse=True)
def respostas_no_relogio_do_teste(monkeypatch):
    """O envio usa a data do teste e a leitura, a do computador: lê sempre os últimos dias."""
    monkeypatch.setattr(C, "leitura_desde", lambda: datetime.now() - timedelta(days=1))
    monkeypatch.setattr(C, "_contatos", lambda: {r[0]: "2020-01-01 00:00:00" for r in database.conexao().execute(
        "SELECT chave FROM boas_vindas WHERE enviada_em <> ''")})
    leitura = fila.Fila._leitura
    monkeypatch.setattr(fila.Fila, "_leitura", lambda self, agora: leitura(self, datetime.now()))


# ------------------------------------------------------------ preparo
def test_prepara_so_empresa_nova_e_nao_envia(tarefa, servidor):  # noqa: F811
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, [lead(n) for n in range(1, 8)], "Concluída", "", 1)
    por_nome = {x["nome"]: x["id"] for x in leads.listar()}
    P.registrar([numero(1)], P.NAO_QUER)
    P.registrar([numero(2)], P.AUTORIZOU, "Telefone")
    m = D.registrar_envio(numero(3), "Oi", por_nome["Farmácia 3"])
    D.concluir_envio(m["id"], "X")
    D.salvar_verificados({numero(4): False})
    with database.conexao() as con:
        con.execute("INSERT INTO clientes (tipo, nome, celular) VALUES ('J', 'Cliente', '(65) 99999-0005')")
    assert rodar(tarefa, *range(1, 8), 7)["boas_vindas"] == 2
    assert pendentes() == ["Farmácia 6", "Farmácia 7"] and para_empresas(servidor) == []
    assert "Farmácia 6" in B.listar("Para aprovar")[0]["texto"] and "{saudacao}" in B.listar("Para aprovar")[0]["texto"]
    assert rodar(tarefa, *range(1, 9))["boas_vindas"] == 1                  # a mesma empresa não entra duas vezes
    assert A.execucoes()[0]["boas_vindas"] == 1


def test_retirada_da_lista_recusada_ou_contatada_depois(tarefa):
    rodar(tarefa, 1, 2, 3)
    L.retirar(A.obter(tarefa)["lista_id"], [leads.listar()[0]["id"]])
    ids = [b["id"] for b in B.listar("Para aprovar")]
    B.recusar(ids[:1])
    assert rodar(tarefa, 1, 2, 3)["boas_vindas"] == 0 and len(pendentes()) == 2
    B.devolver(ids[:1])
    P.registrar([numero(2)], P.NAO_QUER)
    B.revisar()
    assert len(pendentes()) == 2 and B.listar("Não enviadas")[0]["motivo"] == "Não quer receber"


def test_saudacao_sem_saida_ou_excluida(tarefa):
    s = M.salvar_saudacao({"nome": "Sem saída", "texto": "Olá, {nome}!"})
    d = {"nome": "", "parametros": busca.Parametros("x", "MT", "Cuiabá"), "montar_lista": False, "lista": "", "repetir": A.DIARIA, "dias": "", "hora": "8",
         "data": "", "boas_vindas": True, "saudacao_id": s}
    with pytest.raises(ValueError, match="oferecer a saída"):
        A.salvar(d)
    with pytest.raises(ValueError, match="Escolha a saudação"):
        A.salvar({**d, "saudacao_id": None})
    M.excluir(A.obter(tarefa)["saudacao_id"])
    assert A.situacao(A.listar()[0]) == "Sem saudação"
    r = rodar(tarefa, 1)
    assert r["situacao"] == A.INCOMPLETA and r["na_lista"] == 1 and "saudação da tarefa foi excluída" in r["mensagem"]


def test_editar(tarefa):
    rodar(tarefa, 1)
    b = B.listar("Para aprovar")[0]
    for texto, erro in (("Oi", "saída"), ("Oi {nome}, responda SAIR", "uma empresa só"), ("{x} SAIR", "desconhecido"), (" ", "Escreva")):
        with pytest.raises(ValueError, match=erro):
            B.editar(b["id"], texto)
    B.editar(b["id"], "{saudacao}! Responda SAIR para sair.")
    assert B.texto_final(B.listar("Para aprovar")[0]["texto"], QUARTA) == "Bom dia! Responda SAIR para sair."


# ------------------------------------------------------------ aprovação
def test_nada_e_aprovado_sem_o_teste_confirmado(tarefa, servidor):  # noqa: F811
    rodar(tarefa, 1, 2)
    f, janela = abrir_fila()
    assert "teste para o seu próprio número" in aprovar(f, janela)[1]
    enviar_teste(chegou=False)
    assert "teste para o seu próprio número" in aprovar(f, janela)[1]
    servidor.guardar = False                    # o servidor não guarda mensagens: SAIR não seria lido
    enviar_teste()
    servidor.guardadas.clear()
    assert "não guardou" in aprovar(f, janela)[1]
    servidor.guardar = True
    enviar_teste()
    servidor.instancias["Teste"] = "close"
    assert "desconectado" in aprovar(f, janela)[1]
    andar(f, janela)
    assert B.na_fila() == 0 and para_empresas(servidor) == []


def test_limite_de_dez_por_aprovacao_e_por_dia(tarefa, servidor):  # noqa: F811
    rodar(tarefa, *range(1, 16))
    enviar_teste()
    f, janela = abrir_fila()
    assert "até 10" in aprovar(f, janela, 11)[1] and B.na_fila() == 0
    assert aprovar(f, janela, 10)[0] == {"aprovadas": 10, "sem_whatsapp": 0}
    assert "Já há 10 na fila" in aprovar(f, janela, 1)[1]
    andar(f, janela, 4)
    assert aprovar(f, janela, 4)[0]["aprovadas"] == 4
    andar(f, janela, 9)
    assert len(para_empresas(servidor)) == 10 and B.na_fila() == 4          # o resto fica para outro dia
    andar(f, janela, 1, QUARTA + timedelta(days=1))
    assert len(set(para_empresas(servidor))) == 11


def test_horario_e_intervalo(tarefa, servidor):  # noqa: F811
    rodar(tarefa, 1, 2)
    enviar_teste()
    f, janela = abrir_fila()
    aprovar(f, janela)
    for fora in (QUARTA.replace(hour=8), QUARTA.replace(hour=17), datetime(2027, 1, 2, 10)):     # cedo, tarde, sábado
        f.passo(fora)
        esperar(f, janela)
    assert para_empresas(servidor) == []
    f.passo(QUARTA)
    esperar(f, janela)
    f.passo(QUARTA + timedelta(minutes=4))
    esperar(f, janela)
    assert para_empresas(servidor) == [numero(1)]
    f.passo(QUARTA + timedelta(minutes=5))
    esperar(f, janela)
    assert para_empresas(servidor) == [numero(1), numero(2)] and B.contagem()["Enviadas"] == 2
    assert next(c for _, p, c in servidor.pedidos if "/send" in p and c["number"] == numero(1))["text"].startswith("Bom dia!")


def test_previsao(tarefa):
    sexta = datetime(2027, 1, 8, 16, 50)
    assert [h.strftime("%d %H:%M") for h in B.previsao(3, sexta)] == ["08 16:50", "08 16:55", "11 09:00"]
    assert len({h.date() for h in B.previsao(11, QUARTA)}) == 2


def test_numero_sem_whatsapp_sai_antes_do_envio(tarefa, servidor):  # noqa: F811
    rodar(tarefa, 1, 2)
    enviar_teste()
    servidor.com_whatsapp = {numero(2)}
    f, janela = abrir_fila()
    assert aprovar(f, janela)[0] == {"aprovadas": 1, "sem_whatsapp": 1}
    assert B.listar("Não enviadas")[0]["motivo"] == "Sem WhatsApp"
    rodar(tarefa, 3)
    servidor.com_whatsapp = set()
    assert "Nenhuma das empresas" in aprovar(f, janela)[1]


# ------------------------------------------------------------ envio e paradas
def preparar_lote(tarefa, n):
    rodar(tarefa, *range(1, n + 1))
    enviar_teste()
    f, janela = abrir_fila()
    assert aprovar(f, janela, 10)[0]["aprovadas"] == min(n, 10)
    return f, janela


def test_sair_na_ultima_hora_e_parar(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 3)
    P.registrar([numero(1)], P.NAO_QUER)
    andar(f, janela)
    assert para_empresas(servidor) == [numero(2)]
    assert B.parar("Você parou.") == 1
    andar(f, janela, 2)
    assert para_empresas(servidor) == [numero(2)] and pendentes() == ["Farmácia 3"] and B.aviso() == "Você parou."


def test_tres_falhas_param_e_resultado_incerto_nao_repete(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 6)
    servidor.resposta_envio = (500, {"message": "erro"})
    andar(f, janela, 5)
    assert len(para_empresas(servidor)) == 3 and len(pendentes()) == 3 and "falhas seguidas" in B.aviso()
    assert len(set(para_empresas(servidor))) == 3
    servidor.resposta_envio = (201, {"key": {"id": "X"}})
    aprovar(f, janela)
    andar(f, janela, 4)
    assert len(set(para_empresas(servidor))) == len(para_empresas(servidor)) == 6


def test_desconexao_devolve_para_aprovar(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 2)
    servidor.instancias["Teste"] = "close"
    andar(f, janela)
    assert para_empresas(servidor) == [] and len(pendentes()) == 2 and "desconectado" in B.aviso()


def test_fechar_o_programa(tarefa, servidor):  # noqa: F811
    preparar_lote(tarefa, 3)
    B.registrar_proxima(QUARTA)                 # caiu no meio do envio
    abrir_fila()
    assert B.contagem() == {"Para aprovar": 2, "Na fila": 0, "Enviadas": 1, "Não enviadas": 0}
    assert B.listar("Enviadas")[0]["situacao"] == B.INCERTA and "fechado" in B.aviso()


def test_duas_janelas_nao_enviam_a_mesma(tarefa):
    preparar_lote(tarefa, 1)
    assert B.registrar_proxima(QUARTA) and B.registrar_proxima(QUARTA) is None


# ------------------------------------------------------------ respostas
def test_respostas(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 4)
    andar(f, janela, 4)
    servidor.responde(numero(1), "Sim!")
    servidor.responde(numero(2), "sair")
    servidor.responde(numero(3), "Sim, quanto custa?")
    f.ler()
    esperar(f, janela)
    atuais = P.atuais()
    assert atuais[numero(1)]["situacao"] == P.AUTORIZOU and atuais[numero(1)]["origem"] == "Resposta no WhatsApp"
    assert atuais[numero(2)]["situacao"] == P.NAO_QUER and numero(3) not in atuais
    assert {b["chave"]: b["resposta"] for b in B.listar("Enviadas")} == {numero(1): "sim", numero(2): "saiu", numero(3): "respondeu", numero(4): ""}
    assert B.respostas_abertas() == 1 and {r["campanha"] for r in C.respostas()} == {"Boas-vindas"}
    servidor.responde(numero(2), "sim")         # quem saiu só volta por decisão da pessoa
    servidor.responde(numero(1), "SAIR")
    f.ler()
    esperar(f, janela)
    assert {n: r["situacao"] for n, r in P.atuais().items()} == {numero(1): P.NAO_QUER, numero(2): P.NAO_QUER}


@pytest.mark.parametrize("texto, vale", [("SIM", True), ("sim, pode enviar", True), ("Sim por favor 🙂", True), ("sim, mas agora não", False),
                                         ("não", False), ("Assim não", False), ("sim sair", False), ("", False)])
def test_sim(texto, vale):
    assert C.respondeu_sim(texto) is vale


def test_muitos_sair_param_o_envio(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 6)
    andar(f, janela, 3)
    for n in (1, 2, 3):
        servidor.responde(numero(n), "SAIR")
    andar(f, janela, 2)
    assert len(para_empresas(servidor)) == 3 and len(pendentes()) == 3 and "pediram para sair" in B.aviso()
    aprovar(f, janela)                          # a pessoa viu o aviso e aprovou de novo
    andar(f, janela)
    assert len(para_empresas(servidor)) == 4


# ------------------------------------------------------------ backup
def test_backup_antigo_nao_repete(tarefa, servidor):  # noqa: F811
    f, janela = preparar_lote(tarefa, 3)
    andar(f, janela)
    decididas = B.decididas()
    with database.conexao() as con:             # como estava antes da aprovação, e sem a empresa 1
        con.execute("DELETE FROM boas_vindas WHERE chave = ?", (numero(1),))
    B.manter_decididas(decididas)
    f.recomecar()
    assert rodar(tarefa, 1, 2, 3)["boas_vindas"] == 0
    assert B.contagem()["Enviadas"] == 1 and B.ritmo(QUARTA)[1] == 1 and pendentes() == ["Farmácia 2", "Farmácia 3"]


# ------------------------------------------------------------ tela
def test_tela(app, tarefa, servidor, monkeypatch):  # noqa: F811
    import boas_vindas_tela
    import estilo as E
    perguntas, erros = [], []
    monkeypatch.setattr(E, "confirmar", lambda pai, titulo, texto: perguntas.append(texto) or True)
    monkeypatch.setattr(E, "erro", lambda pai, texto, titulo="": erros.append(texto))
    rodar(tarefa, *range(1, 13))
    app.mostrar("agente")
    t = app.tela("agente")
    assert t.nb.tab(1, "text") == "Para aprovar (12)"
    t.nb.select(1)
    app.update()
    aba = t.aprovar
    assert len(aba.marcadas) == 10 and aba.bt_aprovar.cget("text") == "Aprovar 10 mensagens" and not t.bt_nova.winfo_manager()
    aba._alternar([list(aba.linhas)[11]])
    assert "Desmarque 1" in aba.lb_previsao.cget("text") and aba.bt_aprovar.instate(["disabled"])
    aba._marcar_primeiras()
    aba.aprovar()
    assert "envie um teste" in erros[0]

    def ate(condicao):
        fim = time.time() + 10
        while not condicao() and time.time() < fim:
            app.update()
            time.sleep(.01)
        assert condicao()
    j = boas_vindas_tela.JanelaTeste(aba, "Oi")
    j.confirmar()
    ate(lambda: j.chegou)
    aba.aprovar()
    ate(lambda: B.na_fila() == 10)
    ate(lambda: not app.fila.ocupada)
    assert "ainda não autorizaram" in perguntas[-1] and t.nb.tab(1, "text") == "Para aprovar (2)"
    app.update()
    assert aba.bt_parar.winfo_manager()
    aba.parar()
    assert B.na_fila() == 0 and not aba.bt_parar.winfo_manager() and para_empresas(servidor) == []
    aba._desmarcar()
    aba._alternar([list(aba.linhas)[0]])
    aba.recusar()
    aba.cb.set("Não enviadas")
    aba.atualizar()
    assert len(aba.linhas) == 1
    aba.devolver()
    assert len(pendentes()) == 12 and not erros[1:]


def test_desligar_o_copiloto_para_tudo(app, tarefa, servidor):  # noqa: F811
    rodar(tarefa, 1)
    enviar_teste()
    B.aprovar(B.listar("Para aprovar"))
    app.mostrar("agente")
    app.tela("agente").v_ligado.set(False)
    app.tela("agente")._ligar()
    assert B.na_fila() == 0
    with pytest.raises(ValueError, match="desligado"):
        B.conferir_aprovacao([1])
