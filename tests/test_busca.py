import json
import threading

import pytest

import busca

P = dict(tipo="farmácias", uf="MT", cidade="Cuiabá")


def test_busca_completa(motor, banco):
    andamento = []
    r = busca.executar(busca.Parametros(**P, bairro="Centro"), threading.Event(), andamento.append)
    assert r.situacao == "Concluída" and len(r.linhas) == 3
    pedido = motor.pedidos[0]
    assert pedido["keywords"] == ["farmácias em Centro, Cuiabá - MT"]
    assert (pedido["lat"], pedido["lon"]) == ("-15.5961", "-56.0967")
    assert (pedido["lang"], pedido["country"], pedido["depth"]) == ("pt", "br", 5)
    assert motor.jobs == {}                         # nada fica guardado no motor
    assert ("3 empresas encontradas no Google Maps", 25) in andamento


def test_filtro_de_telefone(motor, banco):
    r = busca.executar(busca.Parametros(**P, so_telefone=True), threading.Event(), lambda i: None)
    assert [l["place_id"] for l in r.linhas] == ["p1", "p2"]


def test_cancelar_guarda_o_que_ja_foi_encontrado(motor, banco):
    motor.modo = "lento"
    parar = threading.Event()
    r = busca.executar(busca.Parametros(**P), parar, lambda i: parar.set() if "empresas" in i[0] else None)
    assert r.situacao == "Cancelada" and len(r.linhas) == 3
    assert motor.jobs == {}


def test_bloqueio_do_google_vira_busca_incompleta(motor, banco):
    motor.modo = "bloqueio"
    r = busca.executar(busca.Parametros(**P), threading.Event(), lambda i: None)
    assert r.situacao == "Incompleta" and len(r.linhas) == 3
    assert "O Google limitou" in r.mensagem


@pytest.mark.parametrize("troca", [{"tipo": " "}, {"uf": ""}, {"cidade": "Cidade que não existe"}])
def test_validacao(troca):
    with pytest.raises(busca.ErroBusca):
        busca.validar(busca.Parametros(**{**P, **troca}))


def test_cidade_inteira_usa_grade_e_texto_com_hifen_nao_vira_opcao():
    a = busca.montar_argumentos(busca.Parametros(tipo="--proxy=x", uf="MT", cidade="Cuiabá",
                                                 abrangencia="Cidade inteira (demorada)"))
    assert "--city=Cuiabá, Mato Grosso, Brasil" in a and "--grid" in a
    assert a[a.index("--") + 1:] == ["--proxy=x em Cuiabá - MT"]


def test_cidade_inteira_pesquisa_nove_areas_urbanas(motor, banco):
    r = busca.executar(busca.Parametros(**P, abrangencia="Cidade inteira (demorada)", emails=False, redes=False),
                       threading.Event(), lambda i: None)
    assert r.situacao == "Concluída" and len(r.linhas) == 3 and len(motor.pedidos) == 9
    assert all(abs(float(j["lat"]) + 15.5961) < 0.1 and abs(float(j["lon"]) + 56.0967) < 0.1 for j in motor.pedidos)


def test_municipios():
    assert len(busca.municipios()) == 27
    assert sum(len(e["cidades"]) for e in busca.municipios().values()) == 5571


@pytest.mark.parametrize("emails,redes,linha,pct", [
    (True, True, "emails: 5/10 checked", 62.5), (True, True, "socials: 10/10 checked", 100),
    (True, False, "emails: 10/10 checked", 100), (False, True, "socials: 0/10 checked", 75)])
def test_percentual(emails, redes, linha, pct):
    assert busca.Tradutor(busca.Parametros(**P, emails=emails, redes=redes))(linha)[1] == pct


def por_nome(nome, **extra):
    return busca.Parametros(**{**P, "tipo": nome}, modo="nome", **extra)


@pytest.mark.parametrize("nome,achadas", [
    ("farmacia central", ["p1"]), ("Central Farmácia", ["p1"]), ("Farma SemFone", ["p3"])])
def test_busca_por_nome(motor, banco, nome, achadas):
    r = busca.executar(por_nome(nome, abrangencia="Cidade inteira (demorada)", emails=False, redes=False),
                       threading.Event(), lambda i: None)
    assert [linha["place_id"] for linha in r.linhas] == achadas and r.mensagem == ""
    assert [j["keywords"] for j in motor.pedidos] == [[f"{nome}, Cuiabá - MT"]]     # uma pesquisa só, sem grade
    assert motor.pedidos[0]["depth"] == 1


def test_busca_por_nome_sem_igual_mostra_parecidas_e_avisa(motor, banco):
    r = busca.executar(por_nome("Padaria Xpto", emails=False, redes=False), threading.Event(), lambda i: None)
    assert len(r.linhas) == 3 and "Nenhuma empresa tem exatamente esse nome" in r.mensagem


def test_busca_por_nome_vazio():
    with pytest.raises(busca.ErroBusca, match="nome da empresa"):
        busca.validar(por_nome(" "))


def test_empresa_unica_e_lida_da_ficha(monkeypatch):
    monkeypatch.syspath_prepend(str(busca.paths.RAIZ))
    import motor_servidor
    ficha = [None] * 179
    ficha[10], ficha[11], ficha[178] = "0x1:0x2", "Auto Escola", [["(65) 3000-0000"]]
    corpo = ")]}'\n" + json.dumps([["q", [[None] * 14 + [ficha]]]])
    (empresa,) = motor_servidor.parse_batch(corpo)
    assert empresa["title"] == "Auto Escola" and empresa["phone"] == "(65) 3000-0000"
    assert motor_servidor.parse_batch("[[1, 2]]") == motor_servidor.parse_batch("lixo") == []


def test_avisa_quando_vem_so_o_nome():
    r = busca.avisar_so_nomes(busca.Resultado([{"title": "Central"}], "Concluída"))
    assert "Repita a busca" in r.mensagem and len(r.linhas) == 1
