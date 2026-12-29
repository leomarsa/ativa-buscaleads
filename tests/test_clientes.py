"""Cadastro de clientes. Todos os documentos são fictícios, gerados só para os testes."""
import csv
import time
import tkinter as tk

import pytest

import backup
import clientes_dados as C
import emitente
import exportacao
import funil_dados as F
import leads

CPF, CNPJ, CNPJ_LETRAS = "529.982.247-25", "11.222.333/0001-81", "12.ABC.345/01DE-35"


def pessoa(**extra):
    return {"tipo": "F", "documento": CPF, "nome": "Pessoa Exemplo", **extra}


def empresa(**extra):
    return {"tipo": "J", "documento": CNPJ, "nome": "Empresa Exemplo Ltda", **extra}


def um_lead(**extra):
    leads.salvar_busca({"tipo": "lojas", "uf": "MT", "cidade": "Cuiabá"}, [
        {"place_id": "c1", "title": "Loja Exemplo", "phone": "+55 65 99999-0000", "emails": "a@exemplo.com, b@exemplo.com",
         "address": "Rua A, 10 - Centro, Cuiabá - MT, 78000-000", **extra}], "Concluída", "", 1)
    return leads.listar()[0]


def test_documentos():
    assert C.normalizar_cpf(CPF) == "52998224725" and C.normalizar_cpf(" 111.444.777-35 ") == "11144477735"
    for ruim in ("", "529.982.247-24", "529.982.247-35", "111.111.111-11", "5299822472", "5299822472a", None):
        with pytest.raises(C.ErroCliente):
            C.normalizar_cpf(ruim)
    # exemplo de CNPJ com letras publicado pela Receita Federal
    assert C.normalizar_documento("J", CNPJ_LETRAS.lower()) == "12ABC34501DE35"
    for ruim in ("12.ABC.345/01DE-36", "11.222.333/0001-80", CPF, "12.ABC.345/01DE-3A"):
        with pytest.raises(ValueError):
            C.normalizar_documento("J", ruim)
    assert [C.formatar_documento(C.normalizar_documento(t, d)) for t, d in (("F", CPF), ("J", CNPJ), ("J", CNPJ_LETRAS))] == [
        CPF, CNPJ, CNPJ_LETRAS]


def test_telefones():
    assert [C.formatar_telefone(t) for t in ("65999990000", "+55 (65) 3322-1100", "0800 123 4567", "ramal 12", "")] == [
        "(65) 99999-0000", "(65) 3322-1100", "0800 123 4567", "ramal 12", ""]


def test_salvar_editar_e_repetir(banco):
    a = C.salvar(pessoa(nascimento="05/01/1990", cep="78000000", uf="mt", celular="65999990000", contato="não vale", observacao="a\nb"))
    c = C.obter(a)
    assert (c["documento"], c["nascimento"], c["cep"], c["uf"], c["celular"]) == ("52998224725", "1990-01-05", "78000-000", "MT",
                                                                                 "(65) 99999-0000")
    assert c["contato"] == "" and c["observacao"] == "a\nb" and c["situacao"] == "Ativo"       # contato é só de empresa
    with pytest.raises(C.DocumentoRepetido) as erro:
        C.salvar(pessoa(nome="Outra"))
    assert erro.value.cliente_id == a
    b = C.salvar(empresa(nome_fantasia="Exemplo"))
    with pytest.raises(C.DocumentoRepetido):
        C.salvar(pessoa(), b)
    assert C.salvar({**C.obter(b), "nome": "Novo Nome"}, b) == b and C.obter(b)["nome"] == "Novo Nome"
    C.mudar_situacao(b, False)
    assert not C.obter(b)["ativo"]
    C.excluir(a)
    assert [r["id"] for r in C.listar()] == [b]
    with pytest.raises(C.ErroCliente):
        C.salvar(pessoa(), a)


def test_erros_juntos(banco):
    with pytest.raises(C.ErroCliente) as erro:
        C.salvar({"tipo": "F", "documento": "1", "nome": " ", "nascimento": "31/02/2000", "email": "x", "telefone": "123", "cep": "1",
                  "uf": "XX"})
    assert len(str(erro.value).splitlines()) == 7 and C.listar() == []
    with pytest.raises(C.ErroCliente):
        C.salvar(pessoa(nascimento="01/01/2999"))


def test_a_partir_do_lead(banco):
    lead = um_lead()
    s = C.sugerir(lead)
    assert (s["nome_fantasia"], s["celular"], s["email"], s["cep"], s["municipio"], s["uf"]) == (
        "Loja Exemplo", "(65) 99999-0000", "a@exemplo.com", "78000-000", "Cuiabá", "MT")
    c = C.salvar({**s, "documento": CNPJ, "nome": "Loja Ltda"}, lead_id=lead["id"])
    assert C.do_lead(lead["id"]) == c
    leads.excluir([lead["id"]])
    assert C.obter(c)["lead_id"] is None and C.do_lead(lead["id"]) is None      # o cliente fica sem o lead


def test_enderecos_do_google():
    def partes(texto):
        d = C.separar_endereco(texto, "Cuiabá", "MT")
        return [d.get(c, "") for c in ("logradouro", "numero", "complemento", "bairro", "municipio", "uf", "cep")]
    assert partes("Av. Exemplo, 100 - Centro, Várzea Grande - MT, 78110-000") == ["Av. Exemplo", "100", "", "Centro", "Várzea Grande", "MT", "78110-000"]
    assert partes("R. A, s/n - Sala 2 - Centro, Cuiabá - MT") == ["R. A", "s/n", "Sala 2", "Centro", "Cuiabá", "MT", ""]
    # formatos reais do Google, com nomes trocados: começam pelo nome da empresa
    for texto, esperado in (
            ("R. B, 1855 - Centro Sul", ["R. B", "1855", "", "Centro Sul"]),
            ("Edifício Um - R. do Exemplo, 2754 - Tower sala106 - Centro Sul", ["R. do Exemplo", "2754", "Tower sala106, Edifício Um", "Centro Sul"]),
            ("Av. do Exemplo, n° 888 - 2º andar - Sala 26 - Bosque", ["Av. do Exemplo", "888", "2º andar, Sala 26", "Bosque"]),
            ("Av. Das Amostras N° 843 Anexo Sala 34, 3º andar - Centro", ["Av. Das Amostras", "843", "Anexo Sala 34, 3º andar", "Centro"]),
            ("Rua das Amostras 615 - anexo a - Jardim", ["Rua das Amostras", "615", "anexo a", "Jardim"]),
            ("Rua 99 de Exemplo, 742A - Centro", ["Rua 99 de Exemplo", "742A", "", "Centro"]),
            ("R. do Exemplo, N: 04 - Quadra 19 - Cpa II", ["R. do Exemplo", "04", "Quadra 19", "Cpa II"]),
            ("Avenida das - Av. do Exemplo, 30 - quadra 77 - Jardim", ["Av. do Exemplo", "30", "quadra 77, Avenida das", "Jardim"]),
            ("Fulano de Exemplo - São João", ["Fulano de Exemplo", "", "", "São João"]),
            ("Edifício Um - Poção", ["", "", "Edifício Um", "Poção"]),
            ("Avenida Nove de Exemplo Patio 10, Loja 01", ["Avenida Nove de Exemplo Patio 10, Loja 01", "", "", ""])):
        nome = "Loja Um, Dois | Três - MT"
        d = C.separar_endereco(f"{nome} - {texto}, Cuiabá - MT, 78020-400", "Cuiabá", "MT", nome)
        assert [d[c] for c in ("logradouro", "numero", "complemento", "bairro")] == esperado
        assert (d["municipio"], d["cep"]) == ("Cuiabá", "78020-400")
    assert partes("Rodovia BR-364, km 5") == ["Rodovia BR-364, km 5", "", "", "", "Cuiabá", "MT", ""]


def test_importar_da_busca(banco):
    leads.salvar_busca({"tipo": "lojas", "uf": "MT", "cidade": "Cuiabá"}, [
        {"place_id": f"i{i}", "title": f"Loja {i}", "phone": fone, "emails": email} for i, (fone, email) in enumerate(
            (("(65) 3322-1100", "a@exemplo.com"), ("190", "invalido"), ("", "")))], "Concluída", "", 1)
    assert C.importar(leads.listar()) == 3 and C.importar(leads.listar()) == 0
    c = C.listar()
    assert [(r["nome"], r["documento"], r["telefone"], r["email"]) for r in c] == [
        ("Loja 0", "", "(65) 3322-1100", "a@exemplo.com"), ("Loja 1", "", "", ""), ("Loja 2", "", "", "")]
    C.salvar({**c[0], "documento": CNPJ}, c[0]["id"])           # completa depois
    with pytest.raises(C.DocumentoRepetido):
        C.salvar({**c[1], "documento": CNPJ}, c[1]["id"])


def test_exportar_e_backup(banco, tmp_path):
    C.salvar(empresa(observacao="=1+1"))
    destino = tmp_path / "c.csv"
    assert exportacao.exportar(C.listar(), str(destino), C.COLUNAS_EXPORTAR, "Clientes") == 1
    with open(destino, encoding="utf-8-sig", newline="") as f:
        linha = next(csv.DictReader(f, delimiter=";"))
    assert (linha["CPF/CNPJ"], linha["Observação"]) == (CNPJ, "'=1+1")
    exportacao.exportar(C.listar(), str(tmp_path / "c.xlsx"), C.COLUNAS_EXPORTAR, "Clientes")
    pacote = backup.exportar(backup.fotografar(), str(tmp_path))["caminho"]
    C.excluir(C.listar()[0]["id"])
    backup.importar(backup.abrir(pacote))
    assert [c["documento_formatado"] for c in C.listar()] == [CNPJ]


# ------------------------------------------------------------ janela (precisa de tela)
@pytest.fixture
def app(banco):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    a = main.App()
    a.mostrar("clientes")
    a.update()
    yield a
    a.destroy()


def esperar(app, condicao):
    fim = time.time() + 5
    while not condicao() and time.time() < fim:
        app.update()
        time.sleep(0.01)
    assert condicao()


def test_janela_busca_cep_e_salva(app, monkeypatch):
    import clientes
    monkeypatch.setattr(emitente, "consultar_cep", lambda cep: {"cep": "78000-000", "logradouro": "Rua Exemplo", "municipio": "Cuiabá",
                                                                "uf": "MT"})
    tela = app.tela("clientes")
    j = clientes.JanelaCliente(tela, app)
    j.v["documento"].set(CPF)
    assert "CPF válido" in j.av_doc.cget("text")
    j.v["tipo"].set("J")
    assert j.av_doc.cget("text").strip() == ""              # 11 dígitos ainda não formam um CNPJ
    j.v["tipo"].set("F")
    j.v["nome"].set("Pessoa Exemplo")
    j.v["cep"].set("78000000")
    esperar(app, lambda: j.v["logradouro"].get() == "Rua Exemplo")
    assert (j.v["cep"].get(), j.v["uf"].get()) == ("78000-000", "MT")
    j.confirmar()
    tela.ao_mostrar()
    assert [r["nome"] for r in tela.visiveis] == ["Pessoa Exemplo"]
    for busca, n in (("529982", 1), ("529.982", 1), ("exemplo cuiaba", 1), ("999888", 0)):
        tela.v_texto.set(busca)
        assert len(tela.visiveis) == n, busca


def test_janela_importar(app):
    import clientes
    um_lead()
    j = clientes.JanelaImportar(app.tela("clientes"), app)
    assert j.bt.instate(["disabled"])
    j._todas()
    app.update()
    j.confirmar()
    assert j.importados == 1 and app.tela("clientes").visiveis[0]["nome"] == "Loja Exemplo"
    j = clientes.JanelaImportar(app.tela("clientes"), app)
    assert not j.tv.get_children() and j.fora == 1
    j.destroy()


def test_janela_importar_nao_corta_os_botoes(app):
    """Em qualquer largura de fonte: no Windows, a explicação ganhava uma linha depois de a janela ter tamanho fixo."""
    import clientes
    um_lead()
    for extra in range(0, 60, 4):
        original = clientes.ttk.Label
        def rotulo(pai, **kw):
            if str(kw.get("text", "")).startswith("Entram com"):
                kw["text"] += " " + "i" * extra
            return original(pai, **kw)
        clientes.ttk.Label = rotulo
        try:
            j = clientes.JanelaImportar(app.tela("clientes"), app)
        finally:
            clientes.ttk.Label = original
        for _ in range(3):
            app.update()
            time.sleep(0.01)
        assert j.winfo_height() >= j.winfo_reqheight(), extra
        j.destroy()


def test_janela_busca_cnpj(app, monkeypatch):
    import clientes
    monkeypatch.setattr(emitente, "consultar_cnpj", lambda cnpj: {"razao_social": "EMPRESA LTDA", "cep": "78000000", "telefone": "6533221100",
                                                                  "cnae_fiscal": "1"})
    monkeypatch.setattr(emitente, "consultar_cep", lambda cep: {})
    j = clientes.JanelaCliente(app.tela("clientes"), app, sugestao=C.sugerir(um_lead()))
    j.v["documento"].set(CNPJ)
    j.buscar_cnpj()
    esperar(app, lambda: j.v["nome"].get() == "EMPRESA LTDA")
    assert (j.v["cep"].get(), j.v["telefone"].get(), j.v["nome_fantasia"].get()) == ("78000-000", "(65) 3322-1100", "Loja Exemplo")
    j.destroy()


def test_sem_internet_preenche_a_mao(app, monkeypatch):
    import clientes

    def falha(cep):
        raise emitente.ErroConsulta("Sem conexão com ViaCEP. Preencha manualmente.")
    monkeypatch.setattr(emitente, "consultar_cep", falha)
    j = clientes.JanelaCliente(app.tela("clientes"), app)
    for c, v in (("documento", CPF), ("nome", "Pessoa"), ("cep", "78000-000"), ("logradouro", "Rua Digitada")):
        j.v[c].set(v)
    esperar(app, lambda: "manualmente" in j.av_cep.cget("text"))
    j.confirmar()
    assert C.obter(j.salvo_id)["logradouro"] == "Rua Digitada"


def test_venda_oferece_o_cadastro(app, monkeypatch):
    import clientes
    import funil_janelas
    lead = um_lead()
    F.adicionar([lead["id"]], "Site", F.daqui_a(0), 5)
    oid, abertos = F.abertas()[0]["id"], []
    monkeypatch.setattr(funil_janelas.E.messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(clientes, "cadastrar_lead", lambda pai, app, dados: abertos.append(dados["id"]))
    app.mostrar("funil")
    quadro = app.tela("funil").quadro
    quadro.escolher(oid)
    monkeypatch.setattr(quadro, "_janela", lambda *a: None)
    quadro.ganhar()
    assert abertos == []                                    # a venda foi cancelada na janela
    monkeypatch.setattr(quadro, "_janela", lambda *a: F.ganhar(oid, "Site", 1000, F.date.today().isoformat(), "Rever", F.daqui_a(30)))
    quadro.ganhar()
    assert abertos == [lead["id"]]


def test_importar_abre_completo_e_so_salva(app, monkeypatch):
    """Botão direito > Importar para cadastro de cliente: a ficha se preenche sozinha e basta salvar."""
    import clientes
    import dados_empresa
    from dados_empresa import RECEITA, SITE
    lead = um_lead()
    monkeypatch.setattr(emitente, "consultar_cep", lambda cep: {"cep": "78000-000", "logradouro": "Rua A", "uf": "MT"})
    monkeypatch.setattr(dados_empresa, "completar", lambda dados, avisar: {
        "valores": {"documento": CNPJ, "nome": "LOJA EXEMPLO LTDA", "contato": "Pessoa Exemplo", "atividade": "Outra"},
        "fontes": {"documento": SITE, "nome": RECEITA, "contato": RECEITA, "atividade": RECEITA}, "avisos": ["Aviso de teste."]})
    original = clientes.JanelaCliente

    def janela(*a):
        j = original(*a)
        j.v["atividade"].set("Digitada")                    # não pode ser trocada pelo que chega depois
        esperar(app, lambda: "Preenchido" in j.av_completar.cget("text") and "Endereço" in j.av_cep.cget("text"))
        assert j.winfo_height() >= j.winfo_reqheight()
        j.confirmar()
        return j
    monkeypatch.setattr(clientes, "JanelaCliente", janela)
    monkeypatch.setattr(app.tela("clientes"), "wait_window", lambda j: None)
    cid = clientes.cadastrar_lead(app.tela("clientes"), app, lead)
    c = C.obter(cid)
    assert (c["documento_formatado"], c["nome"], c["contato"], c["atividade"], c["numero"]) == (
        CNPJ, "LOJA EXEMPLO LTDA", "Pessoa Exemplo", "Digitada", "10")
    assert c["lead_id"] == lead["id"]
