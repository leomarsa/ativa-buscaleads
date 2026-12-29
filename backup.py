"""Backup e migração: um único arquivo com o banco, as planilhas exportadas e, com senha, as credenciais.

O pacote é um ZIP. Com senha, o ZIP inteiro é cifrado (AES-256-GCM, chave derivada por scrypt). A chave de API só entra
no pacote com senha, porque a proteção do Windows não funciona em outro computador.
"""
import hashlib
import io
import json
import os
import secrets
import socket
import sqlite3
import string
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import acesso
import boas_vindas
import cofre
import database
import disparos
import imagens
import paths
import permissoes

PREFIXO = "AtivaBuscaLEADs_Backup_"
FORMATO = "AtivaBuscaLEADs-backup"
MAGIA = b"ABLK\x01"
BANCO, MANIFESTO, CREDENCIAIS = "dados/ativabuscaleads.db", "manifesto.json", "credenciais.json"
PLANILHAS, IMAGENS = "planilhas/", "imagens/"
CONTEUDO = (("Leads", "leads"), ("Buscas", "buscas"), ("Números autorizados do WhatsApp", "whatsapp_autorizados"),
            ("Mensagens do WhatsApp", "whatsapp_mensagens"),
            ("Listas de empresas", "listas"), ("Permissões do WhatsApp", "whatsapp_permissoes"),
            ("Campanhas", "campanhas"), ("Funil de vendas", "oportunidades"), ("Clientes", "clientes"),
            ("Pedidos de venda", "pedidos"), ("Usuários", "usuarios"), ("Produtos", "produtos"), ("Serviços", "servicos"),
            ("Tarefas do Copiloto IA", "agente_tarefas"), ("Materiais e saudações", "modelos"), ("Configurações", "configuracoes"))
LIMITE = 2 * 1024 ** 3


class ErroBackup(Exception):
    pass


class ErroSenha(ErroBackup):
    pass


@dataclass
class Pacote:
    caminho: Path
    banco: bytes = field(repr=False)
    manifesto: dict
    credenciais: dict = field(default_factory=dict, repr=False)
    planilhas: dict = field(default_factory=dict, repr=False)
    imagens: dict = field(default_factory=dict, repr=False)
    protegido: bool = False


# ------------------------------------------------------------ cifra
def validar_senha(senha: str):
    if len(senha) < 12 or not any(c.isalpha() for c in senha) or not any(c.isdigit() for c in senha):
        raise ErroBackup("A senha precisa ter no mínimo 12 caracteres, com letras e números.")


def _cifra(senha: str, sal: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 17, r=8, p=1, maxmem=256 * 1024 ** 2, dklen=32))


def _cifrar(dados: bytes, senha: str) -> bytes:
    sal, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return MAGIA + sal + nonce + _cifra(senha, sal).encrypt(nonce, dados, MAGIA)


def _decifrar(dados: bytes, senha: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    n = len(MAGIA)
    try:
        return _cifra(senha, dados[n:n + 16]).decrypt(dados[n + 16:n + 28], dados[n + 28:], MAGIA)
    except (InvalidTag, ValueError):
        raise ErroSenha("Senha incorreta ou arquivo danificado.") from None


def protegido(caminho) -> bool:
    try:
        with open(caminho, "rb") as f:
            return f.read(len(MAGIA)) == MAGIA
    except OSError:
        return False


# ------------------------------------------------------------ exportar
def fotografar() -> tuple:
    """(banco, credenciais) deste momento, na thread principal. A cópia do banco vai sem as credenciais."""
    with tempfile.TemporaryDirectory() as pasta:
        copia = Path(pasta) / "banco.db"
        database.copiar(database.conexao(), copia)
        with closing(sqlite3.connect(copia)) as con:
            con.execute("PRAGMA secure_delete = ON")
            con.execute("DELETE FROM credenciais")
            con.commit()
        return copia.read_bytes(), cofre.todas()


def exportar(foto: tuple, pasta: str, senha: str = "", planilhas: bool = True) -> dict:
    """Grava o pacote e o confere antes de dar o nome definitivo. Pode rodar em outra thread."""
    banco, credenciais = foto
    if senha:
        validar_senha(senha)
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise ErroBackup(f"A pasta de destino não está disponível:\n{pasta}")
    arquivos = [a for a in sorted(paths.subpasta("exports").iterdir())
                if a.is_file() and a.suffix.lower() in (".csv", ".xlsx") and not a.name.startswith("~$")] if planilhas else []
    levar = credenciais if senha else {}
    manifesto = {"formato": FORMATO, "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 "computador": socket.gethostname(), "credenciais": len(levar), "planilhas": len(arquivos)}
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(MANIFESTO, json.dumps(manifesto, ensure_ascii=False))
        z.writestr(BANCO, banco)
        if levar:
            z.writestr(CREDENCIAIS, json.dumps(levar, ensure_ascii=False))
        for a in arquivos:
            z.write(a, PLANILHAS + a.name)
        for a in sorted(paths.subpasta(imagens.PASTA).iterdir()):
            if imagens.NOME.fullmatch(a.name):
                z.write(a, IMAGENS + a.name)
    dados = _cifrar(memoria.getvalue(), senha) if senha else memoria.getvalue()
    destino = pasta / f"{PREFIXO}{datetime.now():%Y-%m-%d_%H%M%S}.zip{'.aes' if senha else ''}"
    parcial = destino.with_name(destino.name + ".parcial")
    try:
        parcial.write_bytes(dados)
        abrir(parcial, senha)
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
    return {**manifesto, "caminho": str(destino), "tamanho": len(dados)}


# ------------------------------------------------------------ abrir e conferir
def abrir(caminho, senha: str = "") -> Pacote:
    """Lê e confere o arquivo inteiro. Nada do sistema é alterado. Pode rodar em outra thread."""
    caminho = Path(caminho)
    try:
        if caminho.stat().st_size > LIMITE:
            raise ErroBackup("O arquivo é grande demais para ser um backup do AtivaBuscaLEADs.")
        dados = caminho.read_bytes()
    except OSError as exc:
        raise ErroBackup(f"Não foi possível ler o arquivo.\n\n{exc}") from None
    if dados.startswith(b"SQLite format 3\x00"):
        criado = datetime.fromtimestamp(caminho.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        p = Pacote(caminho, dados, {"formato": FORMATO, "criado_em": criado, "computador": "", "credenciais": 0, "planilhas": 0})
    else:
        cifrado = dados.startswith(MAGIA)
        p = _ler_zip(caminho, _decifrar(dados, senha) if cifrado else dados)
        p.protegido = cifrado
    p.manifesto["conteudo"] = _conferir_banco(p.banco)
    return p


def _ler_zip(caminho: Path, dados: bytes) -> Pacote:
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            if sum(i.file_size for i in z.infolist()) > LIMITE:
                raise ErroBackup("O conteúdo do arquivo é grande demais para ser um backup do AtivaBuscaLEADs.")
            manifesto = json.loads(z.read(MANIFESTO))
            if manifesto.get("formato") != FORMATO:
                raise ErroBackup("Este arquivo não é um backup do AtivaBuscaLEADs.")
            nomes = z.namelist()
            planilhas, figuras = {}, {}
            for n in nomes:             # a leitura confere o CRC de cada arquivo
                nome = n[len(PLANILHAS):]
                if n.startswith(PLANILHAS) and nome and not set(nome) & set('/\\:') and nome.lower().endswith((".csv", ".xlsx")):
                    planilhas[nome] = z.read(n)
                elif n.startswith(IMAGENS) and imagens.NOME.fullmatch(n[len(IMAGENS):]):
                    figuras[n[len(IMAGENS):]] = z.read(n)
            return Pacote(caminho, z.read(BANCO), manifesto,
                          json.loads(z.read(CREDENCIAIS)) if CREDENCIAIS in nomes else {}, planilhas, figuras)
    except (zipfile.BadZipFile, KeyError, ValueError, AttributeError, NotImplementedError, RuntimeError, EOFError):
        raise ErroBackup("O arquivo está danificado ou não é um backup do AtivaBuscaLEADs.") from None


def _conferir_banco(dados: bytes) -> dict:
    with tempfile.TemporaryDirectory() as pasta:
        copia = Path(pasta) / "banco.db"
        copia.write_bytes(dados)
        try:
            with closing(sqlite3.connect(copia)) as con:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ErroBackup("O banco de dados do backup está danificado.")
                versao = con.execute("PRAGMA user_version").fetchone()[0]
                tabelas = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not {"leads", "buscas", "busca_leads", "configuracoes"} <= tabelas:
                    raise ErroBackup("Este banco não é do AtivaBuscaLEADs.")
                if versao > database.VERSAO:
                    raise ErroBackup("O backup foi feito por uma versão mais nova do AtivaBuscaLEADs. Atualize o programa antes.")
                return {rotulo: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for rotulo, t in CONTEUDO if t in tabelas}
        except sqlite3.DatabaseError:
            raise ErroBackup("O banco de dados do backup está danificado.") from None


# ------------------------------------------------------------ importar
def importar(p: Pacote) -> dict:
    """Troca os dados atuais pelos do pacote, na thread principal. Se algo falhar, os dados anteriores voltam."""
    anterior, bloqueados = database.fazer_backup("antes_importacao"), permissoes.bloqueados()
    enviados, decididas, usuarios = disparos.enviados(), boas_vindas.decididas(), acesso.fotografar()
    try:
        _gravar_banco(p.banco)
        permissoes.manter_bloqueios(bloqueados)         # quem pediu para sair depois do backup continua fora
        disparos.manter_enviados(enviados)              # e quem já recebeu uma campanha não recebe de novo
        boas_vindas.manter_decididas(decididas)         # nem boas-vindas, nem quem foi recusado
        acesso.manter(usuarios)                         # um backup sem usuários não deixa o programa sem senha
        disparos.recuperar()
        for nome, conteudo in p.imagens.items():
            if not imagens.existe(nome):
                imagens.caminho(nome).write_bytes(conteudo)
        for nome, valor in p.credenciais.items():
            cofre.salvar(nome, valor)
    except BaseException:
        _gravar_banco(Path(anterior).read_bytes())
        raise
    copiadas, falhas = 0, 0
    for nome, conteudo in p.planilhas.items():
        destino = paths.subpasta("exports") / nome
        if not destino.exists():        # planilha que já existe aqui não é substituída
            try:
                destino.write_bytes(conteudo)
                copiadas += 1
            except OSError:
                falhas += 1
    return {"copia_anterior": anterior, "credenciais": len(p.credenciais), "planilhas": copiadas, "falhas": falhas}


def _gravar_banco(dados: bytes):
    with tempfile.TemporaryDirectory() as pasta:
        copia = Path(pasta) / "banco.db"
        copia.write_bytes(dados)
        with closing(sqlite3.connect(copia)) as origem:
            origem.backup(database.conexao())           # uma transação: ou entra inteiro, ou nada muda
    database.inicializar()                              # aplica as migrações se o backup for de versão anterior


# ------------------------------------------------------------ procurar
def procurar() -> list:
    """Pacotes nas pastas mais comuns e cópias do banco na pasta de backups. Não entra em subpastas."""
    casa, backups = Path.home(), paths.subpasta("backups")
    pastas = [backups, paths.RAIZ]
    for base in (casa, casa / "OneDrive"):
        pastas += [base / n for n in ("Desktop", "Área de Trabalho", "Downloads", "Documents", "Documentos")]
    if os.name == "nt":
        pastas += [Path(f"{letra}:\\") for letra in string.ascii_uppercase[3:]]
    achados = {}
    for pasta in pastas:
        try:
            for a in pasta.iterdir():
                if a.name.startswith(PREFIXO) and a.name.endswith((".zip", ".zip.aes")):
                    tipo = "Pacote protegido por senha" if a.suffix == ".aes" else "Pacote"
                elif pasta == backups and a.suffix == ".db":
                    tipo = "Cópia do banco"
                else:
                    continue
                st = a.stat()
                achados[a.resolve()] = {"caminho": str(a), "arquivo": a.name, "tipo": tipo, "pasta": str(pasta),
                                        "tamanho": st.st_size, "data": st.st_mtime}
        except OSError:                 # pasta inexistente ou unidade sem mídia
            continue
    return sorted(achados.values(), key=lambda a: (a["tipo"] == "Cópia do banco", -a["data"]))


def tamanho(n: int) -> str:
    return (f"{n / 1024 ** 2:.1f} MB" if n >= 1024 ** 2 else f"{max(1, round(n / 1024))} KB").replace(".", ",")
