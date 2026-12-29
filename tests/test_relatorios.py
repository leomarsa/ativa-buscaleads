"""Relatórios: contagens conferidas à mão, períodos e arquivos exportados."""
from datetime import date

import openpyxl
import pytest

import database
import relatorios_dados as R
import relatorios_saida as S

pytestmark = pytest.mark.usefixtures("banco")
DEZ = date(2026, 12, 1), date(2026, 12, 31)
TUDO = None, None


def sql(texto, *args):
    with database.conexao() as con:
        return con.execute(texto, args).lastrowid


def lead(n, cidade="Cuiabá", dia="2026-12-10", **k):
    d = {"chave": f"c{n}", "nome": f"Empresa {n}", "cidade": cidade, "uf": "MT", "criado_em": f"{dia} 09:00:00", **k}
    return sql(f"INSERT INTO leads ({', '.join(d)}) VALUES ({', '.join('?' * len(d))})", *d.values())


def negocio(n, criada="2026-12-01 08:00:00", passos=(), **k):
    d = {"lead_id": lead(n), "criada_em": criada, "acao_data": "2099-01-01", **k}
    if passos:
        d["etapa"] = passos[-1][0]
    oid = sql(f"INSERT INTO oportunidades ({', '.join(d)}) VALUES ({', '.join('?' * len(d))})", *d.values())
    antes = "a_contatar"
    sql("INSERT INTO oportunidade_eventos (oportunidade_id, titulo, para, criado_em) VALUES (?, 'Entrou no funil', 'a_contatar', ?)", oid, criada)
    for etapa, quando in passos:
        sql("INSERT INTO oportunidade_eventos (oportunidade_id, titulo, de, para, criado_em) VALUES (?, 'x', ?, ?, ?)", oid, antes, etapa, quando)
        antes = etapa
    return oid


def cards(r):
    return {c[0]: c[2] for c in r.cards}


def linha(r, nome):
    return next(l for l in r.linhas if l["nome"] == nome)


def rel(chave):
    return next(r for r in R.RELATORIOS if r.chave == chave)


def test_periodos():
    hoje = date(2026, 3, 31)
    assert R.periodo("Este mês", hoje) == (date(2026, 3, 1), hoje)
    assert R.periodo("Mês passado", hoje) == (date(2026, 2, 1), date(2026, 2, 28))
    assert R.periodo("Últimos 7 dias", hoje) == (date(2026, 3, 25), hoje)
    assert R.periodo(R.TUDO, hoje) == TUDO
    assert R.anterior(date(2026, 3, 1), hoje) == (date(2026, 2, 1), date(2026, 2, 28))
    assert R.anterior(date(2026, 3, 1), date(2026, 3, 10)) == (date(2026, 2, 1), date(2026, 2, 10))
    assert R.anterior(date(2026, 3, 25), hoje) == (date(2026, 3, 18), date(2026, 3, 24))
    assert R.ler_periodo("01/12/2026", "31/12/2026") == DEZ
    for ruim in (("31/12/2026", "01/12/2026"), ("", "01/12/2026"), ("32/12/2026", "01/12/2026")):
        with pytest.raises(R.ErroRelatorio):
            R.ler_periodo(*ruim)


def test_formatos():
    assert R.mostrar(123456, R.REAIS) == "R$ 1.234,56" and R.mostrar(-150, R.REAIS) == "-R$ 1,50"
    assert R.mostrar(33.333, R.PERCENTUAL) == "33,3%" and R.mostrar(100.0, R.PERCENTUAL) == "100%"
    assert R.mostrar(1.0, R.DIAS) == "1 dia" and R.mostrar(0.96, R.DIAS) == "1 dia" and R.mostrar(2.5, R.DIAS) == "2,5 dias"
    assert R.mostrar(None, R.PERCENTUAL) == "–" and R.mostrar(12345, R.INTEIRO) == "12.345"


def test_leads_no_periodo_com_limites():
    a = lead(1, telefone="65", dia="2026-12-01")
    lead(2, cidade="Sinop", site="x.com", dia="2026-12-31")
    lead(3, dia="2026-11-30")
    lead(4, cidade="", uf="", dia="2026-12-05")
    sql("INSERT INTO clientes (tipo, nome, lead_id) VALUES ('J', 'A', ?)", a)
    r = R.leads_captados(*DEZ, "Cidade")
    assert r.total == {"leads": 3, "telefone": 1, "email": 0, "sem_site": 2, "funil": 0, "clientes": 1}
    assert r.cards[0][4] == "1 no período anterior"
    assert [l["nome"] for l in r.linhas] == ["Cuiabá - MT", "Sinop - MT", R.VAZIO]
    assert R.leads_captados(*TUDO, "Cidade").total["leads"] == 4
    assert [l["nome"] for l in R.leads_captados(*TUDO, "Mês").linhas] == ["nov/2026", "dez/2026"]


def test_buscas():
    for enc, novos, dia in ((10, 5, "2026-12-02"), (10, 1, "2026-12-09"), (9, 9, "2026-10-01")):
        sql("INSERT INTO buscas (tipo, uf, cidade, situacao, encontrados, novos, criada_em) VALUES ('Farmácia', 'MT', 'Cuiabá', 'Concluída', ?, ?, ?)",
            enc, novos, dia + " 10:00:00")
    r = R.buscas_realizadas(*DEZ, "Tipo ou nome")
    assert r.linhas == [{"nome": "Farmácia", "buscas": 2, "encontrados": 20, "novos": 6, "aproveitamento": 30.0, "ultima": "2026-12-09 10:00:00"}]


def test_funil_conta_etapas_puladas_e_quem_voltou():
    negocio(1)
    negocio(2, passos=(("contatado", "2026-12-03 08:00:00"), ("proposta", "2026-12-04 08:00:00")), valor=50000)
    negocio(3, passos=(("contatado", "2026-12-05 08:00:00"),), desfecho="ganho", valor=100000, encerrada_em="2026-12-08")
    negocio(4, passos=(("em_conversa", "2026-12-02 08:00:00"), ("contatado", "2026-12-03 08:00:00")), desfecho="perdido", motivo="Preço", encerrada_em="2026-12-03")
    negocio(5, criada="2026-11-01 08:00:00")
    r = R.funil_conversao(*DEZ)
    assert [l["chegaram"] for l in r.linhas] == [4, 3, 3, 2, 2, 1]
    assert linha(r, "Venda fechada")["seguiram"] == 50
    assert linha(r, "Proposta")["agora"] == 1 and linha(r, "Proposta")["valor"] == 50000 and linha(r, "Proposta")["tempo"] is None
    assert linha(r, "A contatar")["tempo"] == pytest.approx((2 + 4 + 1) / 3)
    assert linha(r, "Contatado")["tempo"] == pytest.approx((1 + 3 + 0) / 3)
    assert cards(r) == {"Entraram no funil": 4, "Viraram venda": 1, "Perdidas": 1, "Em aberto": 2}


def test_ganhos_e_perdas():
    negocio(1, servico="Site", desfecho="ganho", valor=100000, encerrada_em="2026-12-08")
    negocio(2, servico="Site", desfecho="perdido", motivo="Preço", etapa="proposta", encerrada_em="2026-12-09")
    negocio(3, servico="Totem", desfecho="ganho", valor=300000, encerrada_em="2026-12-31")
    negocio(4, servico="Totem", desfecho="ganho", valor=70000, encerrada_em="2026-11-30")
    r = R.negociacoes_encerradas(*DEZ, "Serviço")
    assert r.total == {"encerradas": 3, "ganhas": 2, "perdidas": 1, "taxa": pytest.approx(66.67, abs=.01), "valor": 400000, "media": 200000}
    assert r.cards[0][4] == "R$ 700,00 no período anterior"
    assert [b[0] for b in r.barras] == ["Totem", "Site"]
    m = R.negociacoes_encerradas(*DEZ, "Motivo da perda")
    assert m.linhas[0]["nome"] == "Preço" and m.linhas[0]["proposta"] == 1 and m.total["perdidas"] == 1


def test_mensagens_so_as_enviadas_no_periodo():
    cid = sql("INSERT INTO campanhas (nome, inicio, dias, hora_inicio, hora_fim, limite_dia, intervalo_min) VALUES ('Natal', '', '', '', '', 1, 1)")
    for n, (situacao, resposta, dia) in enumerate((("enviada", "respondeu", "2026-12-02"), ("enviada", "saiu", "2026-12-03"), ("falha", "", "2026-12-03"),
                                                   ("enviada", "", "2026-11-03"))):
        mid = sql("INSERT INTO whatsapp_mensagens (instancia, numero, conteudo, status, enviada_em) VALUES ('i', '1', 't', 'enviada', ?)", dia + " 10:00:00")
        sql("INSERT INTO campanha_destinatarios (campanha_id, empresa, numero, chave, texto, situacao, resposta, mensagem_id) VALUES (?, 'E', '1', ?, 't', ?, ?, ?)",
            cid, str(n), situacao, resposta, mid)
    # boas-vindas trazidas de um backup não têm a mensagem ligada
    sql("INSERT INTO boas_vindas (tarefa, empresa, numero, chave, texto, situacao, resposta, criada_em, enviada_em) "
        "VALUES ('Farmácias', 'E', '1', 'b', 't', 'enviada', 'sim', '2026-12-04', '2026-12-04 09:00:00')")
    r = R.campanhas(*DEZ)
    assert [(l["nome"], l["tipo"], l["enviadas"], l["respostas"], l["saidas"]) for l in r.linhas] == [
        ("Farmácias", "Boas-vindas", 1, 1, 0), ("Natal", "Campanha", 2, 2, 1)]
    assert r.total["enviadas"] == 3 and r.cards[0][4] == "1 no período anterior"


def test_catalogo_estoque_e_custo():
    for codigo, custo, preco, estoque, minimo, ativo in (("P1", 1000, 2000, 2500, 3000, 1), ("P2", None, 500, 1000, None, 1), ("P3", 9000, None, 9000, None, 0)):
        sql("INSERT INTO produtos (codigo, nome, categoria, finalidade, unidade, custo, preco, estoque, estoque_minimo, ativo) "
            "VALUES (?, ?, 'Rede', 'venda', 'Metro', ?, ?, ?, ?, ?)", codigo, codigo, custo, preco, estoque, minimo, ativo)
    rede = linha(R.catalogo(None, None, "Categoria"), "Rede")
    assert rede == {"nome": "Rede", "itens": 2, "produtos": 2, "servicos": 0, "sem_preco": 0, "minimo": 1, "margem": 50.0, "estoque": 2500}
    sem = R.catalogo(None, None, "Categoria", com_custo=False)
    assert not {"margem", "estoque"} & {c.chave for c in sem.colunas} and "custo" not in str(sem.cards) + sem.nota


@pytest.mark.parametrize("cheio", (False, True))
def test_todos_geram_e_exportam(tmp_path, cheio):
    if cheio:
        negocio(1, servico="Site <b>&", desfecho="ganho", valor=150050, encerrada_em="2026-12-08")
        for n in range(2, 90):
            lead(n, cidade=f"=Cidade {n}")
    for r in R.RELATORIOS:
        for agrupar in r.agrupar or ("",):
            res = r.gerar(*TUDO, agrupar)
            chaves = {c.chave for c in res.colunas}
            assert all(chaves <= set(l) for l in res.linhas) and set(res.total or {}) <= chaves and len(res.cards) == 4
            for ext in ("pdf", "xlsx", "csv"):
                S.exportar(r, res, "Todo o período", tmp_path / f"r.{ext}")
            assert (tmp_path / "r.pdf").read_bytes().startswith(b"%PDF")
    if cheio:
        res = R.negociacoes_encerradas(*TUDO, "Serviço")
        S.exportar(rel("negociacoes"), res, "", tmp_path / "v.xlsx")
        ws = openpyxl.load_workbook(tmp_path / "v.xlsx").active
        titulos = [c.value for c in ws[1]]
        assert ws.cell(2, titulos.index("Valor fechado (R$)") + 1).value == 1500.5 and ws.cell(3, 1).value == "Total"
        S.exportar(rel("leads"), R.leads_captados(*TUDO, "Cidade"), "", tmp_path / "l.csv")
        assert "'=Cidade" in (tmp_path / "l.csv").read_text(encoding="utf-8-sig")
