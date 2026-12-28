"""Regras do funil de vendas."""
import sqlite3
from datetime import date, timedelta

import pytest

import backup
import database
import funil_dados as F
import leads
import permissoes

HOJE = date.today().isoformat()


def salvar(n=3, telefone="(65) 9999{}-0000"):
    leads.salvar_busca({"tipo": "farmácias", "uf": "MT", "cidade": "Cuiabá"}, [
        {"place_id": f"f{i}", "title": f"Empresa {i:02d}", "phone": telefone.format(i)} for i in range(n)], "Concluída", "", 1)
    return [r["id"] for r in sorted(leads.listar(), key=lambda r: r["nome"])]


def entrar(ids, por_dia=50):
    F.adicionar(ids, "Site", F.daqui_a(0), por_dia)
    return [o["id"] for o in sorted(F.abertas(), key=lambda o: o["nome"])]


def test_datas_e_valores():
    assert [F.ler_valor(t) for t in ("", "1500", "1.500,00", "R$ 1.234.567,8", "0,05")] == [None, 150000, 150000, 123456780, 5]
    for ruim in ("abc", "1.50", "10.5", "-3", "1,234"):
        with pytest.raises(F.ErroFunil):
            F.ler_valor(ruim)
    assert (F.mostrar_valor(150000), F.mostrar_valor(123456780), F.mostrar_valor(5)) == ("R$ 1.500", "R$ 1.234.567,80", "R$ 0,05")
    assert F.ler_data("05/01/2027") == "2027-01-05" and F.mostrar_data("2027-01-05") == "05/01/2027"
    assert F.ler_hora("9:05") == "09:05" and F.ler_hora(" ") == ""
    for ler, ruim in ((F.ler_data, "31/02/2027"), (F.ler_hora, "25:00")):
        with pytest.raises(F.ErroFunil):
            ler(ruim)
    sexta = date(2027, 1, 8)
    assert [F.dia_util(sexta + timedelta(days=d)).isoformat() for d in range(4)] == ["2027-01-08", "2027-01-11", "2027-01-11", "2027-01-11"]


def test_adicionar_distribui_em_dias_uteis(banco):
    ids = salvar(7)
    inicio = date.today() + timedelta(days=(4 - date.today().weekday()) % 7 + 7)       # uma sexta-feira
    segunda, terca = inicio + timedelta(days=3), inicio + timedelta(days=4)
    r = F.adicionar(ids[:4], "Site", inicio.isoformat(), 3)
    assert r["dias"] == {inicio.isoformat(): 3, segunda.isoformat(): 1}
    # quem já está no funil fica de fora, e os dias já ocupados contam
    r = F.adicionar(ids, "Site", inicio.isoformat(), 3)
    assert r["no_funil"] == 4 and r["dias"] == {segunda.isoformat(): 2, terca.isoformat(): 1}
    assert F.total_abertas() == 7
    for inicio, por_dia in ((HOJE, 0), (HOJE, 51), ("2020-01-01", 5)):
        with pytest.raises(F.ErroFunil):
            F.prever(ids, inicio, por_dia)


def test_contato_muda_etapa_e_fica_no_historico(banco):
    o, *_ = entrar(salvar(1))
    F.registrar_contato(o, "Telefone", "Demonstrou interesse", "Falar com a Ana", "em_conversa", "Ligar", F.daqui_a(1), "14:00")
    d = F.obter(o)
    assert (d["etapa"], d["acao"], d["acao_hora"], d["ultima_nota"]) == ("em_conversa", "Ligar", "14:00", "Falar com a Ana")
    F.mudar_etapa(o, "em_conversa", "Ligar", F.daqui_a(5))                  # só adiou: não entra no histórico
    F.anotar(o, "Prefere de manhã")
    assert [e["titulo"] for e in F.historico(F.obter(o))] == [
        "Anotação", "Telefone: Demonstrou interesse · A contatar para Em conversa", "Entrou no funil"]
    for args in (("Fax", "x", "", "contatado", "Ligar", HOJE), ("Telefone", " ", "", "contatado", "Ligar", HOJE),
                 ("Telefone", "x", "", "a_contatar", "Ligar", HOJE), ("Telefone", "x", "", "contatado", "", HOJE),
                 ("Telefone", "x", "", "contatado", "Ligar", "2020-01-01"), ("Telefone", "x", "", "contatado", "Ligar", "")):
        with pytest.raises(F.ErroFunil):
            F.registrar_contato(o, *args)
    assert len(F.historico(F.obter(o))) == 3


def test_historico_traz_o_whatsapp(banco):
    o, *_ = entrar(salvar(1, "(65) 99990-0000"))
    d = F.obter(o)
    with database.conexao() as con:
        con.execute("INSERT INTO whatsapp_mensagens (lead_id, instancia, numero, conteudo, status) "
                    "VALUES (?, 'x', '5565999900000', 'Olá', 'enviada')", (d["lead_id"],))
    assert "WhatsApp enviado" in [e["titulo"] for e in F.historico(d)]


def test_ganhar_e_trazer_de_volta(banco):
    ids = salvar(1)
    o, *_ = entrar(ids)
    for args in (("", 100, HOJE), ("Site", None, HOJE), ("Site", 100, (date.today() + timedelta(days=1)).isoformat()), ("Site", 100, "2020-01-01")):
        with pytest.raises(F.ErroFunil):
            F.ganhar(o, *args, "Pedir indicação", F.daqui_a(30))
    F.ganhar(o, "Site", 150000, HOJE, "Pedir indicação", F.daqui_a(30))
    assert F.total_abertas() == 0 and F.encerradas()[0]["desfecho"] == F.GANHO
    with pytest.raises(F.ErroFunil):
        F.perder(o, "Preço")
    with pytest.raises(F.ErroFunil):
        F.editar(o, valor=None)
    novo = F.trazer_de_volta(o)
    assert F.obter(novo)["etapa"] == "a_contatar" and F.obter(o)["acao_data"] == ""
    with pytest.raises(F.ErroFunil):
        F.trazer_de_volta(o)
    with pytest.raises(sqlite3.IntegrityError):                             # nunca duas abertas para a mesma empresa
        with database.conexao() as con:
            con.execute("INSERT INTO oportunidades (lead_id, acao, acao_data) VALUES (?, 'x', ?)", (ids[0], HOJE))


def test_quem_pediu_para_nao_receber_nao_volta(banco):
    ids = salvar(2)
    a, b = entrar(ids)
    F.perder(a, F.NAO_RECEBER, "Pediu por telefone", F.daqui_a(90))
    d = F.obter(a)
    assert d["acao_data"] == "" and len(permissoes.bloqueados()) == 1
    for acao in (lambda: F.trazer_de_volta(a), lambda: F.mudar_retorno(a, "Ligar", HOJE)):
        with pytest.raises(F.ErroFunil):
            acao()
    assert F.prever(ids, F.daqui_a(0), 5)["bloqueadas"] == 1
    F.perder(b, "Preço", "", F.daqui_a(90))
    F.mudar_retorno(b, "Retomar o contato", F.daqui_a(30))
    assert F.obter(b)["acao_data"] == F.daqui_a(30)
    with pytest.raises(F.ErroFunil):
        F.perder(b, "Preço")


def test_recusa_vale_sem_telefone_celular(banco):
    ids = salvar(1, "")
    o, *_ = entrar(ids)
    F.perder(o, F.NAO_RECEBER)
    assert F.prever(ids, F.daqui_a(0), 5)["bloqueadas"] == 1


def test_lead_do_funil_nao_e_excluido(banco):
    ids = salvar(2)
    o, *_ = entrar(ids[:1])
    assert leads.excluir(ids) == {ids[1]}
    F.retirar(o)
    assert database.conexao().execute("SELECT COUNT(*) FROM oportunidade_eventos").fetchone()[0] == 0
    assert leads.excluir(ids[:1]) == {ids[0]}


def test_servicos_editaveis(banco):
    assert F.servicos() == list(F.SERVICOS)
    F.salvar_servicos(" Site \n\nLoja   virtual\nSite")
    assert F.servicos() == ["Site", "Loja virtual"]
    with pytest.raises(F.ErroFunil):
        F.salvar_servicos(" \n ")


def test_backup_conta_o_funil(banco):
    assert ("Funil de vendas", "oportunidades") in backup.CONTEUDO
