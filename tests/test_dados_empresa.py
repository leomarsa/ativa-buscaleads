"""Busca do que falta no cadastro. Empresas, sites e documentos são fictícios, e nada sai para a internet."""
import socket

import pytest

import dados_empresa as D
import emitente

CNPJ, OUTRO = "11.222.333/0001-81", "11.444.777/0001-61"
LEAD = {"tipo": "J", "nome": "Clínica Girassol Cuiabá", "nome_fantasia": "Clínica Girassol Cuiabá", "telefone": "(65) 3322-1100",
        "site": "https://www.girassol-exemplo.com.br/", "cep": "78000-100", "logradouro": "Rua A", "numero": "10", "bairro": "Centro",
        "municipio": "Cuiabá", "uf": "MT", "atividade": "Clínica"}
RECEITA = {"razao_social": "GIRASSOL SERVICOS MEDICOS LTDA", "nome_fantasia": "GIRASSOL", "email": "FISCAL@EXEMPLO.COM.BR",
           "ddd_telefone_1": "6533221100", "ddd_telefone_2": "65999990000", "municipio": "CUIABA", "uf": "MT", "cep": "78000100",
           "logradouro": "A", "descricao_tipo_de_logradouro": "RUA", "numero": "10", "complemento": "SALA 2", "bairro": "CENTRO",
           "descricao_situacao_cadastral": "ATIVA", "cnae_fiscal_descricao": "Atividade médica",
           "qsa": [{"nome_socio": "SOCIA EXEMPLO", "qualificacao_socio": "Sócio"},
                   {"nome_socio": "PESSOA EXEMPLO", "qualificacao_socio": "Sócio-Administrador"}]}
IE = {"estabelecimento": {"inscricoes_estaduais": [{"inscricao_estadual": "130000001", "ativo": True, "estado": {"sigla": "MT"}},
                                                   {"inscricao_estadual": "999", "ativo": True, "estado": {"sigla": "SP"}}]}}


@pytest.fixture
def rede(monkeypatch):
    """paginas: endereço -> HTML; respostas: trecho do endereço -> resposta da consulta."""
    paginas, respostas = {}, {"cnpj.ws": IE}

    def consultar(url, servico):
        for trecho, d in respostas.items():
            if trecho in url:
                return d
        raise emitente.ErroConsulta(f"Não encontrado em {servico}.")
    monkeypatch.setattr(D, "abrir_pagina", lambda url: (url, paginas[url]) if url in paginas else ("", ""))
    monkeypatch.setattr(emitente, "_consultar", consultar)
    return paginas, respostas


def test_site_e_receita_completam_a_ficha(rede):
    paginas, respostas = rede
    paginas[LEAD["site"]] = """<a href="/fale-conosco">Contato</a><a href="https://wa.me/5565988887777">WhatsApp</a>
        <a href="https://outro-exemplo.com.br/contato">x</a><script>CNPJ 11.444.777/0001-61</script>"""
    paginas["https://www.girassol-exemplo.com.br/fale-conosco"] = f"<p>contato@girassol-exemplo.com.br</p><p>CNPJ: <b>{CNPJ}</b></p>"
    respostas["brasilapi"] = RECEITA
    r = D.completar(LEAD)
    assert r["valores"] == {"celular": "(65) 98888-7777", "email": "contato@girassol-exemplo.com.br", "documento": CNPJ,
                            "nome": "GIRASSOL SERVICOS MEDICOS LTDA", "contato": "Pessoa Exemplo", "complemento": "SALA 2",
                            "inscricao_estadual": "130000001"}
    assert r["fontes"]["documento"] == "site da empresa; o telefone confere" and r["fontes"]["nome"] == D.RECEITA
    assert r["avisos"] == []


def test_cnpj_sem_confirmacao_nao_entra(rede):
    """O site de uma franquia mostra o CNPJ da franqueadora: mesmo nome, outra cidade."""
    paginas, respostas = rede
    paginas[LEAD["site"]] = f"CNPJ {CNPJ}"
    respostas["brasilapi"] = {**RECEITA, "municipio": "SAO PAULO", "uf": "SP", "ddd_telefone_1": "1133334444", "ddd_telefone_2": ""}
    r = D.completar(LEAD)
    assert r["valores"] == {}
    assert CNPJ in r["avisos"][0] and "SAO PAULO - SP" in r["avisos"][0] and "Não preenchi" in r["avisos"][0]
    # mesma cidade, mas sem telefone, endereço ou nome em comum: pode ser de quem fez o site
    respostas["brasilapi"] = {**RECEITA, "razao_social": "AGENCIA WEB CUIABA LTDA", "nome_fantasia": "", "ddd_telefone_1": "", "cep": "",
                              "ddd_telefone_2": ""}
    assert "documento" not in D.completar(LEAD)["valores"]
    del respostas["brasilapi"]                              # consulta fora do ar
    r = D.completar(LEAD)
    assert "documento" not in r["valores"] and "não consegui consultar" in r["avisos"][0]


def test_dono_do_dominio(rede):
    paginas, respostas = rede
    paginas[LEAD["site"]] = "sem documento"
    respostas["rdap.registro.br/domain/girassol-exemplo.com.br"] = {"entities": [
        {"roles": ["registrant"], "publicIds": [{"type": "cnpj", "identifier": CNPJ}]},
        {"publicIds": [{"type": "cpf", "identifier": "529.982.247-25"}]}]}
    respostas["brasilapi"] = RECEITA
    r = D.completar(LEAD)
    assert r["valores"]["documento"] == CNPJ and D.DOMINIO in r["fontes"]["documento"]
    assert D.cnpjs_do_dominio("exemplo.com") == [] and D.cnpjs_do_dominio("com.br") == []


def test_ficha_ja_com_cnpj(rede):
    _, respostas = rede
    respostas["brasilapi"] = {**RECEITA, "descricao_situacao_cadastral": "BAIXADA", "cep": "78000999"}
    r = D.completar({**LEAD, "site": "", "documento": CNPJ, "nome": "Razão Digitada", "complemento": ""})
    assert r["valores"] == {"contato": "Pessoa Exemplo", "email": "fiscal@exemplo.com.br", "celular": "(65) 99999-0000",
                            "inscricao_estadual": "130000001"}      # outro CEP: o complemento de lá não serve
    assert "BAIXADA" in r["avisos"][0]
    # sem CEP nem rua na ficha, o endereço da Receita só entra se for da mesma cidade
    vazio = {**LEAD, "documento": CNPJ, "site": "", "cep": "", "logradouro": "", "numero": "", "bairro": ""}
    assert D.completar(vazio)["valores"]["logradouro"] == "RUA A"
    assert "logradouro" not in D.completar({**vazio, "municipio": "Sinop"})["valores"]


def test_sem_site_ou_em_rede_social(rede, monkeypatch):
    monkeypatch.setattr(D, "abrir_pagina", lambda url: pytest.fail("não devia abrir " + url))
    for site in ("", "https://www.instagram.com/exemplo", "https://exemplo.gov.br"):
        r = D.completar({**LEAD, "site": site})
        assert r["valores"] == {} and r["avisos"] == ["Não encontrei o CNPJ.", "A razão social ficou com o nome do Google."]
    assert D.completar({**LEAD, "site": "https://wa.me/5565988887777"})["valores"] == {"celular": "(65) 98888-7777"}


def test_extracao():
    assert D.achar_cnpjs([f"{CNPJ} 11.222.333/0001-82 CNPJ nº 11444777000161 pedido 11444777000161", CNPJ]) == ["11222333000181", "11444777000161"]
    casa = "girassol-exemplo.com.br"
    assert D.achar_email(["logo@2x.png seu@email.com dev@agencia.com.br loja@gmail.com"], casa) == "loja@gmail.com"
    assert D.achar_email([f"loja@gmail.com <a href='mailto:oi%40{casa}?subject=a'>x</a>"], casa) == f"oi@{casa}"
    assert D.achar_email(["dev@agencia.com.br"], casa) == ""
    protegido = bytes([7, *(b ^ 7 for b in f"a@{casa}".encode())]).hex()
    assert D.achar_email([f'<span data-cfemail="{protegido}"></span>'], casa) == f"a@{casa}"
    assert D.achar_telefones(["(11) 98888-0000 (65) 98888-1111 65 3322.1100 11.222.333/0001-81"], "65") == ("(65) 98888-1111", "(65) 3322-1100")
    assert D.achar_telefones(['<a href="https://api.whatsapp.com/send?text=oi&amp;phone=5565988880000">']) == ("(65) 98888-0000", "")


def test_nao_consulta_a_rede_interna(monkeypatch):
    pedidos = []
    monkeypatch.setattr(D.requests, "get", lambda url, **k: pedidos.append(url))
    for ip in ("127.0.0.1", "192.168.0.1", "169.254.169.254", "::1"):
        monkeypatch.setattr(socket, "getaddrinfo", lambda h, p, ip=ip: [(0, 0, 0, "", (ip, 0))])
        assert D.abrir_pagina("http://exemplo.com.br/") == ("", "")
    assert D.abrir_pagina("file:///etc/passwd") == ("", "") and pedidos == []
