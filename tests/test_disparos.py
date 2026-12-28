import time
from datetime import datetime, timedelta

import pytest
from PIL import Image

import backup
import campanhas_dados
import cofre
import database
import disparos as C
import emitente
import fila
import imagens
import leads
import permissoes as P
import whatsapp_api as W
import whatsapp_dados as D

pytestmark = pytest.mark.usefixtures("banco", "cofre_falso")
QUARTA = datetime(2026, 12, 30, 10, 0)
SEMPRE = {"dias": "0123456", "hora_inicio": "00:00", "hora_fim": "23:59"}


class Janela:
    """O necessário de um widget do Tk para a fila: after() guardado e chamado à mão."""

    def __init__(self):
        self.agenda, self.avisos, self.erros = [], [], []

    def winfo_exists(self):
        return True

    def bind(self, *a, **k):
        pass

    def after(self, ms, f):
        self.agenda.append(f)

    @property
    def mascote(self):
        return self

    def dizer(self, *_, **__):
        pass

    def avisar(self, texto):
        self.avisos.append(texto)

    def registrar_erro(self, exc):
        self.erros.append(exc)


def lead(n):
    return {"place_id": f"p{n}", "title": f"Farmácia {n}", "phone": f"(65) 99999-{n:04d}", "category": "Farmácia" if n % 2 else ""}


def numero(n):
    return f"556599999{n:04d}"


@pytest.fixture
def servidor(evolution):
    evolution.instancias["Teste"] = "open"
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar(ativo="1")
    D.salvar_autorizado("65988880000", "Equipe")
    emitente.salvar({"nome_fantasia": "Ativa"})
    return evolution


@pytest.fixture
def foto(tmp_path):
    caminho = tmp_path / "arte.png"
    Image.new("RGBA", (3000, 1500), (0, 128, 0, 128)).save(caminho)
    return caminho


def criar(total=3, autorizados=(1, 2), **mudar):
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, [lead(n) for n in range(1, total + 1)], "Concluída", "", 1)
    lista = campanhas_dados.criar("Lista")
    campanhas_dados.adicionar(lista, [l["id"] for l in leads.listar()])
    P.registrar([numero(n) for n in autorizados], P.AUTORIZOU, "Telefone")
    return C.salvar({**C.nova(), "nome": "Natal", "lista_id": lista, "texto": "Olá, {nome} de {cidade}!", **SEMPRE, **mudar})


def enviar_teste(cid):
    c = C.campanha(cid)
    m = D.registrar_envio("65988880000", C.montar(c["texto"], {"nome": "X"}), imagem=c["imagem"])
    D.concluir_envio(m["id"], fila.transmitir(D.cliente(), m))
    C.registrar_teste(cid, m["id"])


def abrir_fila():
    janela = Janela()
    f = fila.Fila(janela)
    janela.agenda.clear()                   # o ciclo automático fica fora: os testes chamam passo()
    return f, janela


def esperar(f, janela):
    limite = time.time() + 10
    while f.ocupada and time.time() < limite:
        time.sleep(0.01)
        for chamada in [janela.agenda.pop(0) for _ in range(len(janela.agenda))]:
            chamada()
    assert not f.ocupada and not janela.erros


def comecar(cid):
    f, janela = abrir_fila()
    r = []
    f.iniciar(cid, r.append)
    esperar(f, janela)
    return f, janela, r[0]


def andar(f, janela, vezes=1):
    """Cada passo acontece quando a próxima mensagem já pode sair."""
    for _ in range(vezes):
        with database.conexao() as con:     # recua o último envio, em vez de esperar um minuto
            con.execute("UPDATE whatsapp_mensagens SET criada_em = datetime(criada_em, '-61 seconds') WHERE campanha_id IS NOT NULL")
        f._nao_antes = datetime.min
        f.passo()
        esperar(f, janela)


def envios(servidor):
    return [c["number"] for _, p, c in servidor.pedidos if "/send" in p and c["number"] != "5565988880000"]


def situacoes(cid):
    return [d["situacao"] for d in C.destinatarios(cid)]


# ------------------------------------------------------------ regras
def test_horarios():
    c = {**C.nova(), "inicio": "2026-12-28", "limite_dia": 2, "intervalo_min": 5}
    prox = lambda agora, *a: C.proximo_horario(c, agora, *a)  # noqa: E731
    assert prox(QUARTA) == QUARTA
    assert prox(QUARTA.replace(hour=7)) == QUARTA.replace(hour=9)
    assert prox(QUARTA.replace(hour=17)) == datetime(2026, 12, 31, 9)
    assert prox(QUARTA, QUARTA - timedelta(minutes=2)) == QUARTA + timedelta(minutes=3)
    assert prox(QUARTA, None, 2) == datetime(2026, 12, 31, 9)
    assert prox(datetime(2027, 1, 1, 18)) == datetime(2027, 1, 4, 9)                # sexta à noite: segunda
    assert prox(datetime(2026, 12, 20, 12)) == datetime(2026, 12, 28, 9)            # antes do início
    assert C.previsao(c, 5, QUARTA) == (QUARTA, datetime(2027, 1, 1, 9))
    assert C.previsao(c, 0) is None


@pytest.mark.parametrize("mudar", [{"dias": ""}, {"hora_inicio": "18:00"}, {"hora_fim": "25:00"}, {"limite_dia": 0},
                                   {"limite_dia": 101}, {"intervalo_min": 0}, {"inicio": "x"}, {"nome": " "}])
def test_disparo_invalido(mudar):
    with pytest.raises(ValueError):
        C.salvar({**C.nova(), "nome": "A", **mudar})


@pytest.mark.parametrize("texto,saiu", [("SAIR", True), ("sair.", True), ("Quero sair", True), ("Pare!", True), ("não quero receber", True),
                                        ("SIM", False), ("Vou sair agora, falo com você depois", False), ("Quanto custa?", False),
                                        ("não", False), ("", False), ("Sair por favor, obrigado pela atenção", True)])
def test_pedido_de_saida(texto, saiu):
    assert C.pediu_para_sair(texto) is saiu


def test_imagem(foto, tmp_path):
    nome = imagens.guardar(foto)
    with Image.open(imagens.caminho(nome)) as img:
        assert (img.format, img.mode, img.size) == ("JPEG", "RGB", (1600, 800)) and img.getpixel((5, 5))[0] > 100
    assert imagens.guardar(foto) == nome
    (tmp_path / "x.jpg").write_text("não é imagem")
    with pytest.raises(ValueError):
        imagens.guardar(tmp_path / "x.jpg")
    with pytest.raises(ValueError):
        imagens.caminho("../ativabuscaleads.db")


def test_mensagem_e_modelos(servidor):
    c = {**C.nova(), "texto": "Oi, {nome}! {cidade}"}
    assert C.montar(c["texto"], {"nome": "A {cidade}", "cidade": "Cuiabá"}).startswith("Oi, A {cidade}! Cuiabá\n\nAtiva · Responda SAIR")
    C.validar_mensagem(c)
    for mudar in ({"texto": ""}, {"texto": "{fone}"}, {"texto": "x" * 1000, "imagem": "a" * 64 + ".jpg"}, {"texto": "x" * 4000}):
        with pytest.raises(ValueError):
            C.validar_mensagem({**c, **mudar})
    C.salvar_modelo("Natal", "Oi", "")
    C.salvar_modelo("Natal", "Olá", "")
    assert [m["texto"] for m in C.modelos()] == ["Olá"]


def test_publico_so_com_autorizacao(servidor):
    cid = criar(5, (1, 2, 3, 4))
    P.registrar([numero(3)], P.NAO_QUER)
    D.salvar_verificados({numero(4): False, numero(1): True})
    p = C.publico(C.campanha(cid))
    assert [d["numero"] for d in p["recebem"]] == [numero(1), numero(2)] and p["sem_verificar"] == 1
    assert p["fora"] == {"Não quer receber": 1, "Sem WhatsApp": 1, "Sem autorização": 1}
    assert C.publico({**C.campanha(cid), "texto": "{categoria}"})["fora"]["Sem categoria"] == 1
    with pytest.raises(W.ErroEvolution, match="autorização"):
        D.registrar_envio(numero(5), "oi", next(l["id"] for l in leads.listar() if l["nome"] == "Farmácia 5"), campanha_id=cid)


# ------------------------------------------------------------ fila
def test_campanha_completa_com_imagem(servidor, foto):
    cid = criar(imagem=imagens.guardar(foto))
    assert "teste" in comecar(cid)[2]                               # sem teste não começa
    enviar_teste(cid)
    f, janela, erro = comecar(cid)
    assert erro == "" and envios(servidor) == []
    andar(f, janela)
    f.passo()                                                       # antes do intervalo nada sai
    esperar(f, janela)
    assert envios(servidor) == [numero(1)]
    andar(f, janela, 2)
    assert envios(servidor) == [numero(1), numero(2)]
    corpo = [c for _, p, c in servidor.pedidos if "sendMedia" in p][-1]
    assert corpo["mediatype"] == "image" and corpo["media"].startswith("/9j/") and "Responda SAIR" in corpo["caption"]
    c = C.campanha(cid)
    assert (c["situacao"], c["enviadas"], c["total"]) == ("concluida", 2, 2)
    with pytest.raises(ValueError, match="terminou"):
        C.conferir_inicio(cid)
    andar(f, janela, 2)
    assert len(envios(servidor)) == 2


def test_mudar_a_mensagem_exige_outro_teste(servidor):
    cid = criar()
    enviar_teste(cid)
    assert C.teste_valido(C.campanha(cid))
    C.salvar({**C.campanha(cid), "limite_dia": 5})
    assert C.teste_valido(C.campanha(cid))
    C.salvar({**C.campanha(cid), "texto": "Outro"})
    assert not C.teste_valido(C.campanha(cid))


def test_servidor_que_nao_guarda_mensagens(servidor):
    cid = criar()
    servidor.guardar = False
    enviar_teste(cid)
    assert "não guardou" in comecar(cid)[2] and C.campanha(cid)["situacao"] == "rascunho"


def test_sair_bloqueia_antes_do_proximo_envio(servidor):
    cid = criar(4, (1, 2, 3))
    enviar_teste(cid)
    f, janela, _ = comecar(cid)
    andar(f, janela)
    D.registrar_envio(numero(2), "convite", next(l["id"] for l in leads.listar() if l["nome"] == "Farmácia 2"))
    servidor.responde("556599990001", "Quanto custa?")              # sem o nono dígito, como o WhatsApp costuma informar
    servidor.responde("999@lid", "SAIR", remoteJid="999@lid", remoteJidAlt=numero(2) + "@s.whatsapp.net")
    servidor.responde("556511112222", "conversa que não é da campanha")
    andar(f, janela)
    assert envios(servidor) == [numero(1), numero(3)]
    assert situacoes(cid) == ["enviada", "fora", "enviada"] and P.bloqueados() == {numero(2)}
    r = C.respostas()
    assert sorted(x["texto"] for x in r) == ["Quanto custa?", "SAIR"]
    assert C.destinatarios(cid)[0]["resposta"] == "respondeu"
    P.registrar([numero(2)], P.AUTORIZOU, "Telefone")                # voltou atrás: a resposta antiga não bloqueia de novo
    f.ler()
    esperar(f, janela)
    assert P.bloqueados() == set() and len(C.respostas()) == 2


def test_resposta_sem_numero_e_avisada(servidor):
    cid = criar()
    enviar_teste(cid)
    f, janela, _ = comecar(cid)
    andar(f, janela)
    servidor.responde("1", "SAIR", remoteJid="999@lid")
    f.ler()
    esperar(f, janela)
    assert f.sem_numero == 1


def test_fechar_o_programa_nao_repete(servidor):
    cid = criar()
    enviar_teste(cid)
    comecar(cid)
    C.registrar_proximo(cid)                                        # fechou entre registrar e receber a resposta
    f, janela = abrir_fila()
    assert C.campanha(cid)["situacao"] == "pausada" and situacoes(cid) == ["incerta", "fila"]
    andar(f, janela)
    assert envios(servidor) == []                                   # espera a pessoa retomar
    r = []
    f.iniciar(cid, r.append)
    esperar(f, janela)
    andar(f, janela, 3)
    assert r == [""] and envios(servidor) == [numero(2)] and C.campanha(cid)["situacao"] == "concluida"


def test_paradas_automaticas(servidor):
    cid = criar(5, (1, 2, 3, 4, 5))
    enviar_teste(cid)
    f, janela, _ = comecar(cid)
    servidor.resposta_envio = (400, {"response": {"message": [{"exists": False, "number": "x"}]}})
    andar(f, janela)
    assert situacoes(cid)[0] == "falha" and f.falhas_envio == 0 and D.verificados()[numero(1)] is False
    servidor.resposta_envio = (500, {"message": "falhou"})
    andar(f, janela, 4)
    c = C.campanha(cid)
    assert c["situacao"] == "pausada" and "3 falhas" in c["motivo"] and situacoes(cid) == ["falha", *["incerta"] * 3, "fila"]
    servidor.resposta_envio = (201, {"key": {"id": "M"}})
    f.iniciar(cid, lambda e: None)
    esperar(f, janela)
    servidor.instancias["Teste"] = "close"
    andar(f, janela)
    assert "desconectado" in C.campanha(cid)["motivo"] and situacoes(cid)[-1] == "fila"


def test_sem_ler_respostas_nao_envia(servidor):
    cid = criar()
    enviar_teste(cid)
    f, janela, _ = comecar(cid)
    andar(f, janela)
    servidor._procurar = lambda corpo: []
    andar(f, janela, 3)
    assert len(envios(servidor)) == 1 and "respostas" in C.campanha(cid)["motivo"]


def test_excesso_de_saidas():
    c = {"enviadas": 20, "saidas": 2, "saidas_vistas": 0}
    assert C.excesso_de_saidas(c)
    assert not C.excesso_de_saidas({**c, "saidas_vistas": 2}) and not C.excesso_de_saidas({**c, "enviadas": 19})
    assert not C.excesso_de_saidas({**c, "saidas": 1})


def test_uma_por_vez_e_edicao(servidor):
    cid = criar()
    enviar_teste(cid)
    comecar(cid)
    outra = C.duplicar(cid)
    assert C.campanha(outra)["situacao"] == "rascunho" and not C.teste_valido(C.campanha(outra))
    with pytest.raises(ValueError, match="em andamento"):
        C.conferir_inicio(outra)
    with pytest.raises(ValueError, match="Pause"):
        C.salvar({**C.campanha(cid), "limite_dia": 9})
    C.pausar(cid)
    C.salvar({**C.campanha(cid), "limite_dia": 9})
    with pytest.raises(ValueError, match="duplique"):
        C.salvar({**C.campanha(cid), "texto": "outro"})
    with pytest.raises(ValueError):
        C.excluir(cid)
    C.encerrar(cid)
    assert situacoes(cid) == ["fora", "fora"]
    C.excluir(outra)


def test_backup_leva_imagens_e_nao_repete_envios(servidor, foto, tmp_path):
    cid = criar(imagem=imagens.guardar(foto))
    enviar_teste(cid)
    f, janela, _ = comecar(cid)
    feito = backup.exportar(backup.fotografar(), str(tmp_path))
    andar(f, janela)
    imagens.caminho(C.campanha(cid)["imagem"]).unlink()
    pacote = backup.abrir(feito["caminho"])
    assert pacote.manifesto["conteudo"]["Campanhas"] == 1 and len(pacote.imagens) == 1
    backup.importar(pacote)
    assert situacoes(cid) == ["enviada", "fila"] and C.campanha(cid)["situacao"] == "pausada"
    assert imagens.existe(C.campanha(cid)["imagem"])
    assert cofre.todas() == {}
