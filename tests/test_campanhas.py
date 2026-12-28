import pytest
from conftest import EMPRESAS

import backup
import campanhas_dados as C
import cofre
import database
import leads
import permissoes as P
import whatsapp_api as W
import whatsapp_dados as D

pytestmark = pytest.mark.usefixtures("banco", "cofre_falso")
FIXO, CELULAR = "556533221100", "5565999990000"


@pytest.fixture
def salvos():
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, EMPRESAS, "Concluída", "", 1)
    return {l["chave"].split(":")[1]: l for l in leads.listar()}


def test_nono_digito_e_o_mesmo_contato():
    assert P.chave("(65) 9999-0000") == P.chave("+55 65 99999-0000") == CELULAR
    assert P.chave("(65) 3322-1100") == FIXO
    assert P.chave("+1 212 555 0100") == "12125550100"


def test_registro_de_permissao():
    with pytest.raises(ValueError, match="como"):
        P.registrar([FIXO], P.AUTORIZOU)
    with pytest.raises(ValueError, match="futura"):
        P.registrar([FIXO], P.AUTORIZOU, "Visita", "2999-01-01")
    assert P.atuais() == {}
    P.registrar([FIXO], P.AUTORIZOU, "Visita", "2026-12-01", " falei com a gerente ")
    assert P.atuais()[FIXO]["observacao"] == "falei com a gerente"
    P.registrar([FIXO], P.NAO_QUER)
    assert P.bloqueados() == {FIXO}
    P.registrar([FIXO], P.REMOVIDA)
    assert P.atuais() == {}
    assert database.conexao().execute("SELECT COUNT(*) FROM whatsapp_permissoes").fetchone()[0] == 3      # o histórico fica


def test_listas(salvos):
    lista = C.criar("  Farmácias   de Cuiabá ")
    with pytest.raises(ValueError, match="Já existe"):
        C.criar("FARMÁCIAS DE CUIABÁ")
    with pytest.raises(ValueError):
        C.criar("  ")
    C.renomear(lista, "Farmácias")
    P.registrar([CELULAR], P.NAO_QUER)
    ids = [l["id"] for l in salvos.values()]
    assert C.adicionar(lista, ids) == {"novas": 1, "ja_estavam": 0, "sem_telefone": 1, "bloqueados": 1}
    assert C.adicionar(lista, ids)["ja_estavam"] == 1
    assert [(l["nome"], l["total"]) for l in C.listas()] == [("Farmácias", 1)]
    assert [e["nome"] for e in C.empresas(lista)] == ["Farmácia Central"]
    leads.excluir([salvos["p1"]["id"]])
    assert C.empresas(lista) == []
    C.excluir(lista)
    assert C.listas() == [] and len(leads.listar()) == 2


def test_filtros(salvos):
    todos = list(salvos.values())
    nomes = lambda **f: [l["nome"] for l in C.filtrar(todos, **f)]
    assert nomes(categoria="Drogaria") == ["=Drogaria Ação"]
    assert nomes(cidade="Cuiabá - MT", nota=4.0) == ["Farmácia Central"]
    assert nomes(site="com") == [] and len(nomes(site="sem")) == 3


def test_situacao(salvos):
    todos = list(salvos.values())

    def situacoes():
        C.marcar_situacao(todos)
        return {k: l["_situacao"] for k, l in salvos.items()}

    assert situacoes() == {"p1": P.NOVO, "p2": P.NOVO, "p3": ""}
    with database.conexao() as con:
        con.execute("INSERT INTO whatsapp_mensagens (instancia, numero, conteudo, status) VALUES ('t', ?, 'oi', 'enviada')", (FIXO,))
    P.registrar([CELULAR], P.AUTORIZOU, "Telefone")
    assert situacoes() == {"p1": P.CONTATADO, "p2": P.AUTORIZOU, "p3": ""}


def test_bloqueado_nao_recebe_nem_se_voltar_como_lead_novo(salvos, evolution):
    evolution.instancias["Teste"] = "open"
    D.salvar_configuracao(evolution.url, "Teste", evolution.CHAVE)
    D.salvar(ativo="1")
    m = D.registrar_envio(FIXO, "oi", salvos["p1"]["id"])
    D.concluir_envio(m["id"], erro=W.ErroEvolution("falhou"))
    P.registrar([FIXO], P.NAO_QUER)
    leads.excluir([salvos["p1"]["id"]])
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, EMPRESAS[:1], "Concluída", "", 1)
    novo = next(l for l in leads.listar() if l["nome"] == "Farmácia Central")
    with pytest.raises(W.ErroEvolution, match="não receber"):
        D.registrar_envio(novo["telefone"], "oi", novo["id"])
    with pytest.raises(W.ErroEvolution):
        D.registrar_reenvio(m["id"])
    assert P.listar()[0]["empresa"] == "Farmácia Central"
    assert evolution.pedidos == []


def test_bloqueio_sobrevive_a_backup_antigo(salvos, tmp_path):
    P.registrar([CELULAR], P.AUTORIZOU, "Telefone")
    feito = backup.exportar(backup.fotografar(), str(tmp_path))
    P.registrar([CELULAR, FIXO], P.NAO_QUER)
    pacote = backup.abrir(feito["caminho"])
    assert pacote.manifesto["conteudo"]["Permissões do WhatsApp"] == 1
    backup.importar(pacote)
    assert P.bloqueados() == {CELULAR, FIXO}
    assert cofre.todas() == {}


def test_criar_lista_vazia_e_importar_buscas(salvos):
    lista = C.criar("Farmácias")
    assert C.empresas(lista) == []
    primeira = leads.buscas()[0]["id"]
    n = len(C.separar(leads.listar(primeira))["entram"])
    assert C.adicionar(lista, [r["id"] for r in leads.listar(primeira)])["novas"] == n > 0
    assert C.adicionar(lista, [r["id"] for r in leads.listar(primeira)])["novas"] == 0
