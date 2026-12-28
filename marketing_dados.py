"""Marketing: materiais promocionais das campanhas e saudações do primeiro contato (SQLite). Use somente na thread principal.

Os dois ficam na tabela modelos. O material (uso 'campanha') é o que aparece em Modelo ao criar uma campanha, com texto e
imagem. A saudação (uso 'saudacao') é só texto e vai para uma empresa por vez, na janela Enviar WhatsApp.
Material com chamada tem arte desenhada por arte.py; sem chamada, a imagem é um arquivo escolhido pela pessoa.
"""
import re
import tempfile
from datetime import datetime
from pathlib import Path

import arte
import disparos
import emitente
import imagens
from database import conexao, obter_config, salvar_config
from marketing_textos import FIM, MATERIAIS, ORIGEM, SAUDACOES

MATERIAL, SAUDACAO = "campanha", "saudacao"
CAMPOS_SAUDACAO = ("nome", "cidade", "categoria", "empresa", "saudacao")
PEDIDO_SAIR = "Responda SAIR para não receber mais mensagens."
MODELO_SAUDACAO = f"{ORIGEM}\n\n\n\n{FIM}"
VAZIO = {"id": None, "nome": "", "servico": "", "texto": "", "imagem": "", "chamada": "", "apoio": "", "figura": "", "cor": "", "foto": ""}


def listar(uso: str) -> list:
    return [dict(r) for r in conexao().execute("SELECT * FROM modelos WHERE uso = ? ORDER BY nome COLLATE NOCASE", (uso,))]


def obter(mid: int) -> dict:
    r = conexao().execute("SELECT * FROM modelos WHERE id = ?", (mid,)).fetchone()
    return dict(r) if r else None


def servicos() -> list:
    """Os do cadastro de serviços e os que os materiais já usam."""
    return [r[0] for r in conexao().execute("SELECT nome COLLATE NOCASE AS nome FROM servicos WHERE ativo = 1 UNION "
                                            "SELECT servico FROM modelos WHERE servico <> '' ORDER BY nome COLLATE NOCASE")]


def _gravar(m: dict, uso: str) -> int:
    dados = {k: m[k].strip() for k in VAZIO if k != "id"}
    dados["nome"], dados["servico"] = " ".join(dados["nome"].split()), " ".join(dados["servico"].split())
    if not dados["nome"]:
        raise ValueError("Informe o nome.")
    if len(dados["nome"]) > 80:
        raise ValueError("O nome pode ter até 80 caracteres.")
    if any(o["nome"].casefold() == dados["nome"].casefold() and o["id"] != m["id"] for o in listar(uso)):
        raise ValueError("Já existe outro com este nome.")
    with conexao() as con:
        if m["id"]:
            con.execute(f"UPDATE modelos SET {', '.join(f'{k} = :{k}' for k in dados)} WHERE id = :id", {**dados, "id": m["id"]})
            return m["id"]
        return con.execute(f"INSERT INTO modelos (uso, {', '.join(dados)}) VALUES (:uso, {', '.join(':' + k for k in dados)})",
                           {**dados, "uso": uso}).lastrowid


def excluir(mid: int):
    """As campanhas que já usam o material guardam cópia do texto e da imagem, e continuam iguais."""
    with conexao() as con:
        con.execute("DELETE FROM modelos WHERE id = ?", (mid,))


def duplicar(mid: int) -> int:
    m = obter(mid)
    nomes, base, n = {o["nome"].casefold() for o in listar(m["uso"])}, m["nome"][:68], 1
    nome = f"{base} (cópia)"
    while nome.casefold() in nomes:
        n += 1
        nome = f"{base} (cópia {n})"
    return _gravar({**m, "id": None, "nome": nome}, m["uso"])


# ------------------------------------------------------------ materiais
def contato() -> str:
    """O que aparece no rodapé das artes, conforme a aba Emitente."""
    e = emitente.obter()
    site = re.sub(r"^https?://(www\.)?|/+$", "", e["site"].strip())
    return "  ·  ".join(t for t in (e["telefone"], site) if t)


def desenhar(m: dict):
    """A arte do material, sem gravar."""
    foto = imagens.caminho(m["foto"]) if m["foto"] else None
    if foto and not foto.is_file():
        raise ValueError("O arquivo da foto não foi encontrado. Escolha a foto de novo.")
    return arte.gerar(m, disparos.nome_empresa(), contato(), foto)


def _guardar_arte(m: dict) -> str:
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "arte.png"
        desenhar(m).save(arquivo, compress_level=1)
        return imagens.guardar(arquivo)


def salvar_material(m: dict) -> int:
    m = {**VAZIO, **m}
    if m["chamada"].strip():
        for campo, nome, maximo in (("chamada", "chamada", arte.MAX_CHAMADA), ("apoio", "texto de apoio", arte.MAX_APOIO)):
            if len(m[campo].strip()) > maximo:
                raise ValueError(f"Na arte, {nome} pode ter até {maximo} caracteres.")
        if not m["servico"].strip():
            raise ValueError("Informe o serviço. Ele aparece na arte.")
        m["imagem"] = _guardar_arte(m)
    else:
        m.update(apoio="", figura="", cor="", foto="")
    if not m["texto"].strip():
        raise ValueError("Escreva a mensagem que acompanha o material.")
    estranhos = [c for c in disparos.campos_usados(m["texto"]) if c not in disparos.CAMPOS]
    if estranhos:
        raise ValueError("Campo desconhecido: {" + estranhos[0] + "}. Use {nome}, {cidade} ou {categoria}.")
    return _gravar(m, MATERIAL)


def nova_campanha(m: dict) -> dict:
    """Rascunho, ainda não gravado, com o texto e a imagem do material."""
    return {**disparos.nova(), "nome": m["nome"], "texto": m["texto"], "imagem": m["imagem"]}


# ------------------------------------------------------------ saudações
def periodo(hora: int) -> str:
    return "Bom dia" if 5 <= hora < 12 else "Boa tarde" if 12 <= hora < 18 else "Boa noite"


def montar_saudacao(texto: str, lead: dict, agora: datetime = None, manter_hora=False) -> str:
    """Texto pronto para uma empresa. ValueError se faltar um dado que o texto usa. manter_hora: {saudacao} fica para a hora do envio."""
    valores = {"nome": lead.get("nome"), "cidade": lead.get("cidade"), "categoria": lead.get("categoria"),
               "empresa": disparos.nome_empresa(), "saudacao": "{saudacao}" if manter_hora else periodo((agora or datetime.now()).hour)}
    _conferir_campos(texto)
    usados = disparos.campos_usados(texto)
    if "empresa" in usados and not valores["empresa"]:
        raise ValueError("O texto usa {empresa}. Informe o nome da sua empresa em Configurações, na aba Emitente.")
    for campo in usados:
        if not valores[campo]:
            raise ValueError(f"O texto usa {{{campo}}}, mas este lead não tem essa informação. Retire o campo do texto.")
    return re.sub(r"\{(\w+)\}", lambda m: str(valores[m[1]]), texto.strip())


def _conferir_campos(texto: str):
    estranhos = [c for c in disparos.campos_usados(texto) if c not in CAMPOS_SAUDACAO]
    if estranhos:
        raise ValueError("Campo desconhecido: {" + estranhos[0] + "}. Use {saudacao}, {nome}, {empresa}, {cidade} ou {categoria}.")


def oferece_saida(texto: str) -> bool:
    return re.search(r"\bSAIR\b", texto) is not None


def salvar_saudacao(m: dict) -> int:
    texto = m["texto"].strip()
    if not texto:
        raise ValueError("Escreva o texto da saudação.")
    if len(texto) > disparos.LIMITE_TEXTO:
        raise ValueError(f"O texto pode ter até {disparos.LIMITE_TEXTO} caracteres.")
    _conferir_campos(texto)
    return _gravar({**VAZIO, **{k: m.get(k, VAZIO[k]) for k in ("id", "nome", "servico")}, "texto": texto}, SAUDACAO)


# ------------------------------------------------------------ conjunto pronto
def preparar():
    """Na primeira vez, inclui o conjunto pronto. Depois, refaz as artes quando muda o nome ou o contato no Emitente."""
    assinatura = f"{disparos.nome_empresa()}\n{contato()}"
    if obter_config("marketing_pronto") != "1":
        for uso, prontos, salvar in ((MATERIAL, MATERIAIS, salvar_material), (SAUDACAO, SAUDACOES, salvar_saudacao)):
            nomes = {m["nome"].casefold() for m in listar(uso)}
            for m in prontos:
                if m["nome"].casefold() not in nomes:
                    salvar(m)
        salvar_config("marketing_pronto", 1)
    elif obter_config("marketing_contato") != assinatura:
        for m in listar(MATERIAL):
            if m["chamada"]:
                try:
                    imagem = _guardar_arte(m)
                except (ValueError, OSError):           # foto que sumiu: a arte antiga continua
                    continue
                with conexao() as con:
                    con.execute("UPDATE modelos SET imagem = ? WHERE id = ?", (imagem, m["id"]))
    salvar_config("marketing_contato", assinatura)
