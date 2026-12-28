"""Dados da empresa emitente e consultas públicas de CNPJ (BrasilAPI) e CEP (ViaCEP)."""
import re

import requests

import database

CAMPOS = ("cnpj", "razao_social", "nome_fantasia", "email", "telefone", "inscricao_estadual", "inscricao_municipal", "site",
          "cnae_fiscal", "cep", "logradouro", "numero", "complemento", "bairro", "municipio", "uf", "latitude", "longitude")


class ErroConsulta(Exception):
    pass


def obter() -> dict:
    return {c: database.obter_config("emitente_" + c) for c in CAMPOS}


def salvar(dados: dict) -> dict:
    """Valida e grava. ValueError traz todos os problemas, um por linha."""
    d, erros = {c: str(dados.get(c) or "").strip() for c in CAMPOS}, []
    d["uf"] = d["uf"].upper()
    if d["cnpj"]:
        try:
            d["cnpj"] = normalizar_cnpj(d["cnpj"])
        except ValueError as exc:
            erros.append(str(exc))
    if d["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
        erros.append("Informe um e-mail válido.")
    if d["cep"]:
        cep = re.sub(r"\D", "", d["cep"])
        d["cep"] = f"{cep[:5]}-{cep[5:]}"
        if len(cep) != 8:
            erros.append("O CEP deve ter 8 dígitos.")
    if d["uf"] and not re.fullmatch("[A-Z]{2}", d["uf"]):
        erros.append("A UF deve ter 2 letras.")
    for campo, nome, limite in (("latitude", "latitude", 90), ("longitude", "longitude", 180)):
        d[campo] = d[campo].replace(",", ".")
        try:
            valido = not d[campo] or abs(float(d[campo])) <= limite
        except ValueError:
            valido = False
        if not valido:
            erros.append(f"A {nome} deve estar em graus decimais (ex.: -15.6010).")
    if erros:
        raise ValueError("\n".join(erros))
    database.salvar_configs({"emitente_" + c: v for c, v in d.items()})
    return d


def normalizar_cnpj(valor) -> str:
    """Confere os dígitos verificadores do CNPJ numérico ou alfanumérico."""
    cnpj = re.sub(r"[./\s-]", "", str(valor or "")).upper()
    if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", cnpj) or len(set(cnpj)) == 1:
        raise ValueError("Informe um CNPJ válido, com 14 caracteres.")
    base = cnpj[:12]
    for pesos in ((5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)):
        resto = sum((ord(c) - 48) * peso for c, peso in zip(base, pesos)) % 11
        base += str(11 - resto if resto >= 2 else 0)
    if base != cnpj:
        raise ValueError("Os dígitos verificadores do CNPJ não conferem.")
    return cnpj


def _consultar(url: str, servico: str) -> dict:
    try:
        r = requests.get(url, timeout=(4, 10), allow_redirects=False)
    except requests.RequestException:
        raise ErroConsulta(f"Sem conexão com {servico}. Preencha manualmente.") from None
    if r.status_code == 404:
        raise ErroConsulta(f"Não encontrado em {servico}. Confira o número.")
    if r.status_code != 200:
        raise ErroConsulta(f"{servico} indisponível (HTTP {r.status_code}). Preencha manualmente.")
    try:
        d = r.json()
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise ErroConsulta(f"{servico} devolveu uma resposta inválida.")
    return d


def consultar_cnpj(valor) -> dict:
    d = _consultar(f"https://brasilapi.com.br/api/cnpj/v1/{normalizar_cnpj(valor)}", "BrasilAPI")
    dados = {c: str(d[c]).strip() for c in ("razao_social", "nome_fantasia", "email", "logradouro", "numero", "complemento",
                                            "bairro", "municipio", "uf", "cnae_fiscal", "cep") if d.get(c)}
    dados["telefone"] = str(d.get("ddd_telefone_1") or "").strip()
    return {c: v for c, v in dados.items() if v}


def consultar_cep(valor) -> dict:
    cep = re.sub(r"\D", "", valor or "")
    if len(cep) != 8:
        raise ErroConsulta("O CEP deve ter 8 dígitos.")
    d = _consultar(f"https://viacep.com.br/ws/{cep}/json/", "ViaCEP")
    if d.get("erro"):
        raise ErroConsulta("CEP não encontrado.")
    return {destino: d[origem] for origem, destino in (("cep", "cep"), ("logradouro", "logradouro"), ("bairro", "bairro"),
                                                       ("localidade", "municipio"), ("uf", "uf")) if d.get(origem)}
