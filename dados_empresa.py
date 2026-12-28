"""Procura na internet o que falta no cadastro de uma empresa: o site dela, o registro do domínio e os dados públicos do CNPJ.

Não usa o banco: pode rodar em outra thread. Nada é inventado: um CNPJ só é aproveitado quando outro dado o confirma, e cada valor
traz de onde veio.
"""
import html
import ipaddress
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urljoin, urlsplit

import requests

import clientes_dados as C
import emitente
from busca import simplificar

SITE, RECEITA, DOMINIO, IE = "site da empresa", "Receita Federal", "registro do domínio", "CNPJ.ws"
MAX_PAGINA, MAX_PAGINAS, PRAZO = 600_000, 5, 25
CABECALHOS = {"User-Agent": "Mozilla/5.0 (compatible)", "Accept": "text/html,application/xhtml+xml", "Accept-Language": "pt-BR,pt;q=0.9"}
# endereços de terceiros: o que está escrito neles não é da empresa
PLATAFORMAS = ("facebook.com", "instagram.com", "linkedin.com", "youtube.com", "tiktok.com", "twitter.com", "x.com", "google.com", "goo.gl",
               "linktr.ee", "doctoralia.com.br", "boaconsulta.com", "ifood.com.br", "booking.com", "tripadvisor.com.br", "mercadolivre.com.br",
               "olx.com.br", "gov.br", "whatsapp.com", "wa.me", "bit.ly", "negocio.site", "business.site")
CORREIO_LIVRE = ("gmail.com", "hotmail.com", "outlook.com", "outlook.com.br", "yahoo.com", "yahoo.com.br", "bol.com.br", "uol.com.br",
                 "terra.com.br", "live.com", "icloud.com", "hotmail.com.br", "ig.com.br")
# palavras que não distinguem uma empresa de outra
COMUNS = set("""clinica clinicas medica medico medicos medicina centro hospital instituto grupo empresa comercio comercial servicos servico
    ltda eireli sociedade simples unidade matriz filial loja lojas casa mercado supermercado farmacia drogaria restaurante lanchonete padaria
    pizzaria auto oficina mecanica escola colegio academia salao beleza estetica odontologia odontologica fisioterapia pet shop veterinaria
    advocacia advogados contabilidade contabil engenharia construtora imobiliaria hotel pousada distribuidora industria materiais construcao
    especialidades diagnostico saude brasil para com dos das""".split())

_TIRAR = re.compile(r"<(script|style|noscript)\b.*?</\1\s*>|<!--.*?-->|<[^>]*>", re.S | re.I)
_LINK = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'<>]+)["']""", re.I)
_PAGINAS = re.compile(r"contato|contact|fale-?conosco|sobre|quem-?somos|empresa|institucional|privacidade|privacy|termos|politica", re.I)
_CNPJ = re.compile(r"(?<![\w.])([0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}\s?/\s?[0-9A-Z]{4}\s?-\s?\d{2})(?!\w)", re.I)
_CNPJ_LISO = re.compile(r"CNPJ\D{0,12}(\d{14})(?!\d)", re.I)
_EMAIL = re.compile(r"[a-z0-9][a-z0-9._%+-]{0,63}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,10}(?![\w@])", re.I)
_EMAIL_LIXO = re.compile(r"\.(?:png|jpe?g|gif|svg|webp|css|js)$|^(?:no-?reply|nao-?responda|seu|voce|exemplo|example|usuario|user|nome|name)@|"
                         r"@(?:exemplo|example|dominio|domain|seudominio|seusite|email|sentry|wixpress)\b", re.I)
_WHATS = re.compile(r"(?:wa\.me/|whatsapp\.com/send/?\?[^\"'<>\s]*?phone=|whatsapp://send/?\?[^\"'<>\s]*?phone=)(?:\+|%2B)?([\d\s().-]{10,20})", re.I)
_FONE = re.compile(r"(?<![\d./-])(?:\+?55\s?)?\(?([1-9]\d)\)?[\s.-]?(9[\s.]?\d{4}|[2-5]\d{3})[\s.-]?(\d{4})(?![\d/-])")


# ------------------------------------------------------------ leitura do site
def servidor(url: str) -> str:
    try:
        h = (urlsplit(url if "://" in url else "http://" + url).hostname or "").lower()
    except ValueError:
        return ""
    return h.removeprefix("www.")


def de_plataforma(host: str) -> bool:
    return any(host == p or host.endswith("." + p) for p in PLATAFORMAS)


def _publico(host: str) -> bool:
    """O endereço veio da internet: não deixa o programa consultar a rede interna."""
    try:
        return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in socket.getaddrinfo(host, None))
    except (OSError, ValueError, UnicodeError):
        return False


def abrir_pagina(url: str) -> tuple:
    """(endereço final, HTML), ou ("", "") se não abrir."""
    try:
        for _ in range(5):
            partes = urlsplit(url)
            if partes.scheme not in ("http", "https") or not partes.hostname or not _publico(partes.hostname):
                return "", ""
            with requests.get(url, headers=CABECALHOS, timeout=(5, 8), allow_redirects=False, stream=True) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["Location"])
                    continue
                if r.status_code != 200 or "html" not in r.headers.get("Content-Type", "html").lower():
                    return "", ""
                dados, fim = b"", time.monotonic() + 10
                for parte in r.iter_content(32768):
                    dados += parte
                    if len(dados) > MAX_PAGINA or time.monotonic() > fim:
                        break
                declarada = re.search(rb"charset\s*=\s*[\"']?([\w-]+)", dados[:4000])
                try:
                    return url, dados.decode(declarada[1].decode() if declarada else "utf-8", "replace")
                except LookupError:
                    return url, dados.decode("utf-8", "replace")
    except (requests.RequestException, ValueError, KeyError, UnicodeError):
        pass
    return "", ""


def ler_site(url: str) -> list:
    """HTML da página inicial e das que costumam ter contato e CNPJ, no mesmo site."""
    fim = time.monotonic() + PRAZO
    final, inicial = abrir_pagina(url if "://" in url else "http://" + url)
    if not inicial or de_plataforma(servidor(final)):
        return []
    casa, outras = servidor(final), []
    for link in _LINK.findall(inicial):
        try:
            u = urljoin(final, html.unescape(link)).split("#")[0]
        except ValueError:
            continue
        if servidor(u) == casa and _PAGINAS.search(urlsplit(u).path) and u != final and u not in outras:
            outras.append(u)
    paginas = [inicial]
    pool = ThreadPoolExecutor(MAX_PAGINAS)
    for f in [pool.submit(abrir_pagina, u) for u in outras[:MAX_PAGINAS]]:
        try:
            paginas.append(f.result(timeout=max(0.1, fim - time.monotonic()))[1])
        except TimeoutError:
            break
    pool.shutdown(wait=False, cancel_futures=True)
    return [p for p in paginas if p]


# ------------------------------------------------------------ o que há nas páginas
def _texto(pagina: str) -> str:
    return " ".join(html.unescape(_TIRAR.sub(" ", pagina)).split())


def achar_cnpjs(paginas) -> list:
    achados = []
    for p in paginas:
        texto = _texto(p)
        for bruto in _CNPJ.findall(texto) + _CNPJ_LISO.findall(texto):
            try:
                cnpj = emitente.normalizar_cnpj(bruto)
            except ValueError:
                continue
            if cnpj not in achados:
                achados.append(cnpj)
    return achados


def _protegido(codigo: str) -> str:
    """E-mail escondido pelo Cloudflare."""
    try:
        b = bytes.fromhex(codigo)
        return bytes(x ^ b[0] for x in b[1:]).decode()
    except (ValueError, IndexError):
        return ""


def achar_email(paginas, host: str) -> str:
    """O do próprio domínio ou, na falta dele, um de correio gratuito. Os outros costumam ser de quem fez o site."""
    livres = []
    for p in paginas:
        fontes = [unquote(html.unescape(m)) for m in re.findall(r"mailto:([^\"'?<>]+)", p, re.I)]
        fontes += [_protegido(m) for m in re.findall(r"data-cfemail=[\"']([0-9a-f]+)", p, re.I)] + [_texto(p)]
        for e in (e.lower().strip(".") for f in fontes for e in _EMAIL.findall(f)):
            dominio = e.rpartition("@")[2]
            if _EMAIL_LIXO.search(e):
                continue
            if host and (dominio == host or host.endswith("." + dominio) or dominio.endswith("." + host)):
                return e
            if dominio in CORREIO_LIVRE:
                livres.append(e)
    return livres[0] if livres else ""


def e_celular(fone: str) -> bool:
    return bool(re.fullmatch(r"\(\d\d\) 9\d{4}-\d{4}", fone))


def e_fixo(fone: str) -> bool:
    return bool(re.fullmatch(r"\(\d\d\) [2-5]\d{3}-\d{4}", fone))


def achar_telefones(paginas, ddd: str = "") -> tuple:
    """(celular, fixo). O número do botão de WhatsApp vem primeiro. ddd: descarta os de outra região."""
    zap, texto = [], []
    for p in paginas:
        p = html.unescape(p)
        zap += [C.formatar_telefone(n) for n in _WHATS.findall(p)]
        texto += [C.formatar_telefone(unquote(n)) for n in re.findall(r"href=[\"']tel:([^\"']+)", p, re.I)]
        texto += [C.formatar_telefone("".join(n)) for n in _FONE.findall(_texto(p))]
    todos = [f for f in zap + texto if not ddd or f.startswith(f"({ddd})")]
    return next(filter(e_celular, todos), ""), next(filter(e_fixo, todos), "")


# ------------------------------------------------------------ consultas públicas
def cnpjs_do_dominio(host: str) -> list:
    """CNPJ do dono de um domínio .br, no serviço público do Registro.br. CPF não é aproveitado."""
    partes = host.split(".")
    if len(partes) < 3 or partes[-1] != "br":
        return []
    try:
        d = emitente._consultar(f"https://rdap.registro.br/domain/{'.'.join(partes[-3:])}", "Registro.br")
    except emitente.ErroConsulta:
        return []
    achados, pendentes = [], [d]
    while pendentes:
        x = pendentes.pop()
        if isinstance(x, list):
            pendentes += x
        elif isinstance(x, dict):
            pendentes += x.values()
            if str(x.get("type", "")).lower() == "cnpj":
                try:
                    achados.append(emitente.normalizar_cnpj(x.get("identifier")))
                except ValueError:
                    pass
    return list(dict.fromkeys(achados))


def inscricao_estadual(cnpj: str, uf: str) -> str:
    """A única inscrição ativa no estado. Com nenhuma ou mais de uma, em branco."""
    try:
        d = emitente._consultar(f"https://publica.cnpj.ws/cnpj/{cnpj}", IE)
        ativas = {str(i["inscricao_estadual"]) for i in d["estabelecimento"]["inscricoes_estaduais"]
                  if i.get("ativo") and i.get("inscricao_estadual") and (i.get("estado") or {}).get("sigla") == uf}
    except (emitente.ErroConsulta, KeyError, TypeError, AttributeError):
        return ""
    return ativas.pop() if len(ativas) == 1 else ""


def ficha_receita(cnpj: str) -> dict:
    """Dados públicos do CNPJ com os nomes dos campos do cadastro, e mais "situacao" e "atividade"."""
    d = emitente._consultar(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}", "BrasilAPI")

    def t(chave):
        return " ".join(str(d.get(chave) or "").split())
    cep = re.sub(r"[^0-9]", "", t("cep"))
    f = {"documento": cnpj, "nome": t("razao_social"), "nome_fantasia": t("nome_fantasia"), "email": t("email").lower(),
         "atividade": t("cnae_fiscal_descricao"), "situacao": t("descricao_situacao_cadastral").upper(),
         "logradouro": t("logradouro"), "numero": t("numero"), "complemento": t("complemento"), "bairro": t("bairro"),
         "municipio": t("municipio"), "uf": t("uf"), "cep": f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else ""}
    tipo = t("descricao_tipo_de_logradouro")
    if tipo and f["logradouro"] and not f["logradouro"].upper().startswith(tipo.upper()):
        f["logradouro"] = f"{tipo} {f['logradouro']}"
    fones = [C.formatar_telefone(t(c)) for c in ("ddd_telefone_1", "ddd_telefone_2")]
    f["celular"], f["telefone"] = next(filter(e_celular, fones), ""), next(filter(e_fixo, fones), "")
    socios = [s for s in d.get("qsa") or [] if isinstance(s, dict)]
    adm = [s for s in socios if "administrador" in str(s.get("qualificacao_socio") or "").lower()]
    f["contato"] = " ".join(str(adm[0].get("nome_socio") or "").split()).title() if adm else ""
    return f


# ------------------------------------------------------------ é mesmo desta empresa?
def _palavras(texto: str) -> set:
    return {p for p in re.findall(r"[a-z0-9]{4,}", simplificar(texto)) if p not in COMUNS}


def confirmar(ficha: dict, dados: dict) -> str:
    """O que liga o CNPJ à empresa captada, ou "" se nada liga. Nome igual em outra cidade pode ser a franqueadora: não basta."""
    def n(texto):
        return re.sub(r"[^0-9]", "", texto or "")
    fones = {n(dados.get(c))[-8:] for c in ("telefone", "celular")} - {""}
    if fones & {n(ficha.get(c))[-8:] for c in ("telefone", "celular")}:
        return "o telefone confere"
    cidade = simplificar(dados.get("municipio") or "")
    if not cidade or simplificar(ficha["municipio"]) != cidade:
        return ""
    cep = n(dados.get("cep"))
    if cep and not cep.endswith("000") and cep == n(ficha["cep"]) and n(dados.get("numero")) == n(ficha["numero"]) != "":
        return "o endereço confere"
    lugar = _palavras(f"{dados.get('municipio', '')} {dados.get('bairro', '')}")
    if (_palavras(f"{dados.get('nome_fantasia', '')} {dados.get('nome', '')}") - lugar) & _palavras(f"{ficha['nome']} {ficha['nome_fantasia']}"):
        return "o nome e a cidade conferem"
    return ""


def _mesmo_endereco(ficha: dict, dados: dict) -> bool:
    if dados.get("municipio") and simplificar(dados["municipio"]) != simplificar(ficha["municipio"]):
        return False
    if dados.get("cep"):
        return dados["cep"] == ficha["cep"]
    return not dados.get("logradouro") or (dados.get("numero") == ficha["numero"] != ""
                                           and bool(_palavras(dados["logradouro"]) & _palavras(ficha["logradouro"])))


# ------------------------------------------------------------ tudo junto
def completar(dados: dict, avisar=lambda texto: None) -> dict:
    """dados: campos da ficha, preenchidos ou não. Devolve só o que falta: {"valores": {campo: valor}, "fontes": {campo: fonte}, "avisos"}."""
    valores, fontes, avisos = {}, {}, []

    def por(campo, valor, fonte):
        if valor and not dados.get(campo) and campo not in valores:
            valores[campo], fontes[campo] = valor, fonte

    site, paginas = (dados.get("site") or "").strip(), []
    host = servidor(site)
    if _WHATS.search(unquote(site)):
        por("celular", achar_telefones([unquote(site)])[0], "link de WhatsApp no Google")
    elif host and not de_plataforma(host):
        avisar("Lendo o site da empresa…")
        paginas = ler_site(site)
        if not paginas:
            avisos.append("O site da empresa não abriu.")
    if paginas:
        ddd = re.match(r"\((\d\d)\)", dados.get("telefone") or dados.get("celular") or "")
        celular, fixo = achar_telefones(paginas, ddd[1] if ddd else "")
        por("celular", celular, SITE)
        por("telefone", fixo, SITE)
        por("email", achar_email(paginas, host), SITE)

    ficha, origem = _procurar_cnpj({**dados, **valores}, paginas, host, avisos, avisar)
    if ficha:
        por("documento", C.formatar_documento(ficha["documento"]), origem)
        if ficha["nome"] and dados.get("nome") in (None, "", dados.get("nome_fantasia")):
            valores["nome"], fontes["nome"] = ficha["nome"], RECEITA         # antes estava só o nome do Google
        endereco = C.ENDERECO if _mesmo_endereco(ficha, dados) else ()
        for campo in ("nome_fantasia", "contato", "email", "celular", "telefone", "atividade", *endereco):
            por(campo, ficha[campo], RECEITA)
        if ficha["situacao"] not in ("", "ATIVA"):
            avisos.append(f"Atenção: na Receita, a situação deste CNPJ é {ficha['situacao']}.")
        if not dados.get("inscricao_estadual"):
            avisar("Consultando a inscrição estadual…")
            por("inscricao_estadual", inscricao_estadual(ficha["documento"], dados.get("uf") or ficha["uf"]), IE)
    else:
        if not any("CNPJ" in a for a in avisos):
            avisos.append("Não encontrei o CNPJ.")
        if dados.get("nome") and dados["nome"] == dados.get("nome_fantasia"):
            avisos.append("A razão social ficou com o nome do Google.")
    return {"valores": valores, "fontes": fontes, "avisos": avisos}


def _procurar_cnpj(dados, paginas, host, avisos, avisar) -> tuple:
    """(ficha da Receita, de onde veio o CNPJ), ou (None, "") quando nenhum foi confirmado."""
    if dados.get("documento"):
        try:
            return ficha_receita(emitente.normalizar_cnpj(dados["documento"])), ""
        except (ValueError, emitente.ErroConsulta) as exc:
            avisos.append(str(exc))
            return None, ""
    vistos = set()
    for origem, procurar in ((SITE, lambda: achar_cnpjs(paginas)),
                             (DOMINIO, lambda: cnpjs_do_dominio(host) if host and not de_plataforma(host) else [])):
        avisar("Procurando o CNPJ…")
        for cnpj in [c for c in procurar() if c not in vistos][:3]:
            vistos.add(cnpj)
            numero = C.formatar_documento(cnpj)
            try:
                ficha = ficha_receita(cnpj)
            except emitente.ErroConsulta:
                avisos.append(f"Achei o CNPJ {numero} ({origem}), mas não consegui consultar de quem ele é. Não preenchi.")
                continue
            porque = confirmar(ficha, dados)
            if porque:
                avisos.clear()
                return ficha, f"{origem}; {porque}"
            avisos.append(f"Achei o CNPJ {numero} ({origem}), de {ficha['nome']}, {ficha['municipio']} - {ficha['uf']}. "
                          "Não preenchi, porque nada confirma que é desta empresa.")
    return None, ""
