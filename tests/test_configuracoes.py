import sqlite3

import pytest
import requests
from conftest import EMPRESAS

import backup
import cofre
import database
import emitente
import indicadores
import leads
import paths

SENHA = "senha-de-teste-123"
P = {"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}


class Resposta:
    def __init__(self, dados, codigo=200):
        self.dados, self.status_code = dados, codigo

    def json(self):
        return self.dados


# ------------------------------------------------------------ emitente
def test_emitente(banco):
    d = emitente.salvar({"cnpj": "11.222.333/0001-81", "razao_social": " Empresa ", "uf": "mt", "cep": "78000000",
                         "latitude": "-15,6", "email": "a@b.com"})
    assert (d["cnpj"], d["razao_social"], d["uf"], d["cep"], d["latitude"]) == ("11222333000181", "Empresa", "MT", "78000-000", "-15.6")
    assert emitente.obter() == d
    with pytest.raises(ValueError) as erro:
        emitente.salvar({"cnpj": "11222333000180", "email": "x", "cep": "1", "uf": "M", "longitude": "abc"})
    assert len(str(erro.value).splitlines()) == 5 and emitente.obter() == d


def test_consultas(monkeypatch):
    respostas = {"cnpj": {"razao_social": "EMPRESA", "cnae_fiscal": 6110803, "ddd_telefone_1": "6533221100", "nome_fantasia": None},
                 "ws/78": {"cep": "78000-000", "localidade": "Cuiabá", "uf": "MT", "logradouro": ""}}
    monkeypatch.setattr(requests, "get", lambda url, **k: Resposta(next(v for c, v in respostas.items() if c in url)))
    assert emitente.consultar_cnpj("11222333000181") == {"razao_social": "EMPRESA", "cnae_fiscal": "6110803", "telefone": "6533221100"}
    assert emitente.consultar_cep("78000-000") == {"cep": "78000-000", "municipio": "Cuiabá", "uf": "MT"}
    respostas["ws/78"] = {"erro": "true"}
    with pytest.raises(emitente.ErroConsulta):
        emitente.consultar_cep("78000-000")


# ------------------------------------------------------------ clima e dólar
def test_dolar_usa_a_alternativa(monkeypatch):
    ptax = {"value": [{"cotacaoVenda": 5.0, "dataHoraCotacao": "2026-12-22 13:00:00.1"},
                      {"cotacaoVenda": 5.5, "dataHoraCotacao": "2026-12-23 13:00:00.1"}]}
    monkeypatch.setattr(requests, "get", lambda url, **k: Resposta({}, 429) if "awesome" in url else Resposta(ptax))
    d = indicadores.dolar()
    assert (d["valor"], round(d["variacao"], 2), d["fonte"], d["serie"]) == ("R$ 5,5000", 10, "Banco Central", [5.0, 5.5])
    monkeypatch.setattr(requests, "get", lambda url, **k: Resposta({}))
    with pytest.raises(indicadores.ErroFonte):
        indicadores.dolar()
    with pytest.raises(indicadores.ErroFonte):
        indicadores.clima(-15, -56)


# ------------------------------------------------------------ backup e migração
@pytest.fixture
def dados(banco, cofre_falso):
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    emitente.salvar({"razao_social": "Empresa"})
    cofre.salvar(cofre.EVOLUTION, "minha-chave-secreta")
    (paths.subpasta("exports") / "lista.csv").write_text("a;b")


def outro_computador(monkeypatch, tmp_path):
    database.fechar()
    monkeypatch.setenv("ATIVABUSCALEADS_DADOS", str(tmp_path / "outro"))
    database.inicializar()
    leads.salvar_busca(P, [dict(EMPRESAS[0], place_id="z", title="Só daqui")], "Concluída", "", 5)


def test_migracao_com_senha(dados, monkeypatch, tmp_path):
    r = backup.exportar(backup.fotografar(), tmp_path, SENHA)
    assert (r["credenciais"], r["planilhas"]) == (1, 1) and backup.protegido(r["caminho"])
    assert not list(tmp_path.glob("*.parcial"))
    with pytest.raises(backup.ErroSenha):
        backup.abrir(r["caminho"], "senha-errada-123")
    outro_computador(monkeypatch, tmp_path)
    p = backup.abrir(r["caminho"], SENHA)
    assert p.manifesto["conteudo"]["Leads"] == 3 and "secreta" not in repr(p)
    r = backup.importar(p)
    assert len(leads.listar()) == 3 and emitente.obter()["razao_social"] == "Empresa"
    assert cofre.obter(cofre.EVOLUTION) == "minha-chave-secreta"
    assert (paths.subpasta("exports") / "lista.csv").read_text() == "a;b"
    anterior = sqlite3.connect(r["copia_anterior"])
    assert anterior.execute("SELECT nome FROM leads").fetchall() == [("Só daqui",)]
    anterior.close()


def test_sem_senha_nao_leva_credenciais(dados, tmp_path):
    r = backup.exportar(backup.fotografar(), tmp_path)
    p = backup.abrir(r["caminho"])
    assert (r["credenciais"], p.credenciais) == (0, {})
    copia = tmp_path / "x.db"
    copia.write_bytes(p.banco)
    con = sqlite3.connect(copia)
    assert con.execute("SELECT COUNT(*) FROM credenciais").fetchone()[0] == 0
    con.close()


def test_arquivos_invalidos(dados, tmp_path):
    r = backup.exportar(backup.fotografar(), tmp_path, SENHA)
    conteudo = bytearray(open(r["caminho"], "rb").read())
    conteudo[-40] ^= 1
    casos = {"adulterado.aes": bytes(conteudo), "texto.zip": b"nada", "curto.aes": backup.MAGIA + b"x"}
    outro = sqlite3.connect(tmp_path / "outro.db")
    outro.execute("CREATE TABLE t (a)")
    outro.commit()
    outro.close()
    for nome, c in casos.items():
        (tmp_path / nome).write_bytes(c)
    for nome in (*casos, "outro.db", "inexistente.zip"):
        with pytest.raises(backup.ErroBackup):
            backup.abrir(tmp_path / nome, SENHA)
    with pytest.raises(backup.ErroBackup):
        backup.validar_senha("curta1")


def test_falha_na_importacao_volta_ao_que_era(dados, monkeypatch, tmp_path):
    p = backup.abrir(backup.exportar(backup.fotografar(), tmp_path, SENHA)["caminho"], SENHA)
    outro_computador(monkeypatch, tmp_path)

    def quebrar(*_):
        raise cofre.ErroCofre("falhou")
    monkeypatch.setattr(cofre, "salvar", quebrar)
    with pytest.raises(cofre.ErroCofre):
        backup.importar(p)
    assert [l["nome"] for l in leads.listar()] == ["Só daqui"]


def test_importa_banco_da_versao_1(dados, tmp_path):
    antigo = tmp_path / "v1.db"
    con = sqlite3.connect(antigo)
    con.executescript(database.MIGRACOES[1] + "PRAGMA user_version = 1;")
    con.execute("INSERT INTO leads (chave, nome) VALUES ('a', 'Antigo')")
    con.commit()
    con.close()
    backup.importar(backup.abrir(antigo))
    assert [l["nome"] for l in leads.listar()] == ["Antigo"]
    assert database.conexao().execute("PRAGMA user_version").fetchone()[0] == database.VERSAO


def test_procurar(dados, monkeypatch, tmp_path):
    monkeypatch.setattr(backup.Path, "home", lambda: tmp_path)
    (tmp_path / "Downloads").mkdir()
    r = backup.exportar(backup.fotografar(), tmp_path / "Downloads")
    database.fazer_backup()
    (tmp_path / "Downloads" / "outro.db").write_bytes(b"")
    assert [(a["caminho"], a["tipo"]) for a in backup.procurar()][0] == (r["caminho"], "Pacote")
    assert [a["tipo"] for a in backup.procurar()] == ["Pacote", "Cópia do banco"]
