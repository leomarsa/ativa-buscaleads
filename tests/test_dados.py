import csv

import openpyxl
from conftest import EMPRESAS

import database
import exportacao
import leads

P = {"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá", "bairro": "", "emails": True}


def test_sem_repeticao_e_sem_perder_dados(banco):
    com_email = [dict(EMPRESAS[0], emails="contato@central.com.br"), *EMPRESAS[1:]]
    assert leads.salvar_busca(P, com_email, "Concluída", "", 5)["novos"] == 3
    r = leads.salvar_busca(P, [dict(EMPRESAS[0], phone="(65) 3322-1199"), EMPRESAS[0] | {"phone": ""}], "Concluída", "", 5)
    assert (r["novos"], r["encontrados"]) == (0, 1)
    central = next(l for l in leads.listar() if l["nome"] == "Farmácia Central")
    assert (central["telefone"], central["email"]) == ("(65) 3322-1199", "contato@central.com.br")
    assert len(leads.listar()) == 3 and len(leads.listar(r["id"])) == 1
    leads.excluir_busca(r["id"])
    assert len(leads.listar()) == 3 and leads.totais() == {"leads": 3, "buscas": 1}


def test_resumo_do_dashboard(banco):
    assert leads.resumo()["leads"] == 0
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    r = leads.resumo()
    assert (r["leads"], r["telefone"], r["email"], r["sem_site"], r["semana"]) == (3, 2, 0, 3, 3)
    todos = leads.ranking()
    assert todos["categorias"][0] == ("Farmácia", 2) and todos["cidades"] == [("Cuiabá - MT", 3)]
    ultima = leads.salvar_busca(P, EMPRESAS[1:2], "Concluída", "", 5)["id"]
    assert leads.ranking(ultima)["categorias"] == [("Drogaria", 1)]


def test_migracao_nao_repete_e_backup(banco):
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    database.inicializar()
    assert len(leads.listar()) == 3
    assert database.fazer_backup().endswith(".db")


def test_exportar(banco, tmp_path):
    leads.salvar_busca(P, EMPRESAS, "Concluída", "", 5)
    exportacao.exportar(leads.listar(), tmp_path / "l.csv")
    with open(tmp_path / "l.csv", encoding="utf-8-sig", newline="") as f:
        linhas = {l["Nome"]: l for l in csv.DictReader(f, delimiter=";")}
    assert linhas["Farmácia Central"]["Nota"] == "4,6"
    assert linhas["'=Drogaria Ação"]["Telefone"] == "+55 65 99999-0000"
    exportacao.exportar(leads.listar(), str(tmp_path / "l.xlsx"))
    ws = openpyxl.load_workbook(tmp_path / "l.xlsx").active
    assert ws.max_row == 4 and all(c.data_type != "f" for l in ws for c in l)
