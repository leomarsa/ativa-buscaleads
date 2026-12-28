import pytest
from conftest import EMPRESAS

import cofre
import database
import leads
import whatsapp_api as W
import whatsapp_dados as D

pytestmark = pytest.mark.usefixtures("banco", "cofre_falso")


@pytest.fixture
def pronto(evolution):
    evolution.instancias["Teste"] = "open"
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar(ativo="1")
    return evolution


def novo_lead():
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, EMPRESAS[:1], "Concluída", "", 1)
    return leads.listar()[0]


def test_validacoes():
    assert W.validar_url("https://evo.exemplo.com/ ") == "https://evo.exemplo.com"
    for ruim in ("", "http://evo.exemplo.com", "https://u:s@evo.exemplo.com", "https://evo.exemplo.com/?a=1", "ftp://x", "https://["):
        with pytest.raises(W.ErroEvolution):
            W.validar_url(ruim)
    for texto in ("(65) 99999-0001", "+55 65 99999-0001", "0055 65 99999 0001"):
        assert W.normalizar_numero(texto) == "5565999990001"
    assert W.normalizar_numero("(55) 99999-0001") == "5555999990001"        # DDD 55 não é DDI
    assert W.normalizar_numero("+1 212 555 0100") == "12125550100"
    with pytest.raises(W.ErroEvolution):
        W.normalizar_numero("123")
    for ruim in ("com espaço", "..", "a/b", ""):
        with pytest.raises(W.ErroEvolution):
            W.validar_instancia(ruim)


def test_chave_protegida_e_presa_ao_servidor(evolution):
    with pytest.raises(W.ErroEvolution):
        D.salvar_configuracao(evolution.url, "Teste")                       # falta a chave
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar_configuracao(evolution.url, "Outra")                           # em branco mantém
    assert cofre.obter(cofre.EVOLUTION) == evolution.CHAVE
    with pytest.raises(W.ErroEvolution):
        D.salvar_configuracao("https://outro.exemplo.com", "Outra")         # a chave não vai para outro servidor
    assert D.obter("url") == evolution.url
    assert evolution.CHAVE.encode() not in b"".join(open(database.paths.banco(), "rb"))


def test_instancias(pronto):
    c = D.cliente()
    assert c.verificar() == "2.3.7" and c.estado("Teste") == "open"
    c.criar_instancia("Nova")
    assert c.conectar("Nova") == {"conectado": False, "png": pronto.PNG, "pareamento": "ABCD1234"}
    D.sincronizar_instancias(c.instancias())
    assert [(i["nome"], i["numero"]) for i in D.instancias()] == [("Nova", "5565999990001"), ("Teste", "5565999990001")]
    assert D.situacao() == ("Conectado", "ok")
    D.registrar_estado("Nova", "connecting")
    assert D.obter("estado") == "open"                                      # só a padrão muda o estado geral
    c.excluir_instancia("Nova")
    with pytest.raises(W.ErroEvolution, match="404"):
        c.estado("Nova")
    with pytest.raises(W.ErroEvolution, match="recusada") as erro:
        W.ClienteEvolution(pronto.url, "errada-123").instancias()
    assert "errada-123" not in str(erro.value)


def test_envio_a_autorizado(pronto):
    with pytest.raises(W.ErroEvolution, match="autorizados"):
        D.registrar_envio("65999990001", "oi")
    D.salvar_autorizado("(65) 99999-0001", "Equipe")
    with pytest.raises(W.ErroEvolution, match="cadastrado"):
        D.salvar_autorizado("5565999990001")
    D.salvar(ativo="0")
    with pytest.raises(W.ErroEvolution, match="ative"):
        D.registrar_envio("65999990001", "oi")
    assert D.historico() == []


def test_envio_a_lead(pronto):
    lead = novo_lead()
    m = D.registrar_envio(lead["telefone"], " Olá ", lead["id"])
    assert m["status"] == "enviando" and m["conteudo"] == "Olá"
    D.concluir_envio(m["id"], D.cliente().enviar_texto(m["instancia"], m["numero"], m["conteudo"]))
    assert pronto.pedidos[-1][2] == {"number": "556533221100", "text": "Olá", "linkPreview": False}
    m = D.historico("enviada", "central", lead["id"])[0]
    assert m["mensagem_id"] == "MSG1" and m["enviada_em"] and D.enviadas_hoje() == 1
    with pytest.raises(W.ErroEvolution):
        D.registrar_reenvio(m["id"])                                        # enviada não é repetida
    leads.excluir([lead["id"]])
    assert D.historico()[0]["lead_id"] is None                              # o histórico continua


def test_falhas_de_envio(pronto):
    lead = novo_lead()
    casos = (((400, {"response": {"message": [{"exists": False, "number": "x"}]}}), "não tem WhatsApp", False),
             ((500, {"message": "falhou"}), "HTTP 500", True))
    for resposta, texto, conferir in casos:
        pronto.resposta_envio = resposta
        m = D.registrar_envio(lead["telefone"], "Olá", lead["id"])
        with pytest.raises(W.ErroEvolution) as erro:
            D.cliente().enviar_texto(m["instancia"], m["numero"], m["conteudo"])
        D.concluir_envio(m["id"], erro=erro.value)
        m = D.mensagem(m["id"])
        assert m["status"] == "falha" and texto in m["erro"] and ("pode ter sido entregue" in m["erro"]) == conferir
    assert D.registrar_reenvio(m["id"])["tentativas"] == 2
    D.recuperar_interrompidas()
    assert D.mensagem(m["id"])["status"] == "falha"


def test_nao_segue_redirecionamento(pronto):
    pronto.resposta_envio = (302, {})
    with pytest.raises(W.ErroEvolution, match="redirecionou"):
        D.cliente().enviar_texto("Teste", "5565999990001", "oi")


def test_verificacao_de_numeros(pronto):
    assert D.numero_verificavel("(65) 3322-1100") == "556533221100"
    assert [D.numero_verificavel(t) for t in ("", "0800 123 4567", "123")] == ["", "", ""]
    pronto.com_whatsapp = {"5565999990001"}
    r = D.cliente().verificar_numeros("Teste", ["5565999990001", "556533221100"])
    assert r == {"5565999990001": True, "556533221100": False}
    D.salvar_verificados(r)
    D.salvar_verificados({"556533221100": True})
    assert D.verificados() == {"5565999990001": True, "556533221100": True}
    assert not any("sendText" in caminho for _, caminho, _ in pronto.pedidos)
    pronto.responder = lambda *a: (200, [{"number": "1", "exists": True}, {"number": "2"}, None])
    assert D.cliente().verificar_numeros("Teste", ["2", "3"]) == {}      # resposta estranha não marca ninguém


class Roda:
    """after() mínimo, sem janela."""
    def winfo_exists(self):
        return True

    def bind(self, *a, **k):
        pass

    def after(self, ms, f):
        self.proximo = f


def test_verificacao_em_lotes(pronto, monkeypatch):
    import time

    import verificacao as V
    monkeypatch.setattr(V, "PAUSA_S", 0.01)
    numeros = [f"55659999900{i:02d}" for i in range(45)]
    pronto.com_whatsapp = set(numeros[::2])

    def rodar(cancelar=False):
        roda, fim = Roda(), []
        v = V.Verificacao(roda, numeros, lambda *a: None, lambda *a: fim.append(a))
        if cancelar:
            v.cancelar()
        limite = time.time() + 10
        while not fim and time.time() < limite:
            time.sleep(0.02)
            roda.proximo()
        return v, fim[0]

    v, fim = rodar()
    assert (v.feitos, v.com_whatsapp, fim) == (45, 23, (None, False)) and sum(D.verificados().values()) == 23
    assert [len(c["numbers"]) for _, p, c in pronto.pedidos if "whatsappNumbers" in p] == [20, 20, 5]
    v, fim = rodar(cancelar=True)
    assert v.feitos < 45 and fim == (None, True)
    pronto.instancias["Teste"] = "close"
    v, fim = rodar()
    assert v.feitos == 0 and "desconectado" in str(fim[0])
