"""Ligação entre a interface e o google-maps-scraper-kit: monta a busca, acompanha o andamento e lê o resultado."""
import codecs
import functools
import json
import math
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass

import paths

PORTA = "8791"          # própria, para não disputar a 8080 com outra cópia do kit
MOTOR = str(paths.RAIZ / "motor_busca.py")
PARECIDAS = 5           # empresas mostradas quando nenhuma tem o nome procurado
ESPERA_CANCELAR = 20    # segundos para o motor gravar os resultados parciais antes de ser encerrado
ABRANGENCIAS = {        # rótulo -> argumentos do kit
    "Rápida (até 40 empresas)": ["--depth", "2"],
    "Normal (até 100 empresas)": ["--depth", "5"],
    "Cidade inteira (demorada)": ["--grid", "3", "--depth", "6"],
}
MODOS = {"tipo": "Tipo de negócio", "nome": "Nome da empresa"}
TIPOS = sorted((
    "Academias", "Açougues", "Advogados", "Agências de marketing", "Agências de viagens", "Assistência técnica de celular",
    "Autoescolas", "Autopeças", "Bares", "Barbearias", "Buffets", "Cafeterias", "Casas de ração", "Clínicas de estética",
    "Clínicas de fisioterapia", "Clínicas médicas", "Clínicas odontológicas", "Clínicas veterinárias",
    "Construtoras", "Contadores", "Corretoras de seguros", "Cursos de idiomas", "Distribuidoras de bebidas",
    "Distribuidoras de gás", "Empresas de energia solar", "Empresas de limpeza", "Empresas de segurança", "Escolas",
    "Escritórios de arquitetura", "Farmácias", "Floriculturas", "Funilarias", "Gráficas", "Hamburguerias", "Hotéis",
    "Imobiliárias", "Laboratórios de análises clínicas", "Lava-jatos", "Lojas de calçados", "Lojas de informática",
    "Lojas de materiais de construção", "Lojas de móveis", "Lojas de roupas", "Mercados", "Oficinas mecânicas", "Óticas",
    "Padarias", "Papelarias", "Pet shops", "Pizzarias", "Pousadas", "Provedores de internet", "Restaurantes",
    "Salões de beleza", "Serralherias", "Supermercados", "Transportadoras", "Vidraçarias",
), key=lambda t: t.casefold().replace("ó", "o").replace("ç", "c"))


class ErroBusca(Exception):
    """Mensagem pronta para mostrar a quem usa o programa."""


@dataclass
class Parametros:
    tipo: str           # tipo de negócio ou, com modo="nome", o nome da empresa
    uf: str
    cidade: str
    bairro: str = ""
    abrangencia: str = "Normal (até 100 empresas)"
    emails: bool = True
    redes: bool = True
    so_telefone: bool = False
    so_sem_site: bool = False
    modo: str = "tipo"

    def para_dict(self):
        return asdict(self)


@dataclass
class Resultado:
    linhas: list
    situacao: str       # "Concluída", "Incompleta" ou "Cancelada"
    mensagem: str = ""


# ---------------------------------------------------------------------- cidades
@functools.lru_cache(maxsize=1)
def municipios() -> dict:
    """{UF: {"nome": ..., "cidades": [[nome, população, latitude, longitude], ...]}}. Nomes e Censo 2022 do IBGE,
    coordenadas da GeoNames (ausentes em alguns municípios)."""
    with open(paths.MUNICIPIOS, encoding="utf-8") as f:
        return json.load(f)


def cidades(uf: str) -> list:
    return [c[0] for c in municipios().get(uf, {}).get("cidades", [])]


def validar(p: Parametros):
    if not p.tipo.strip():
        raise ErroBusca("Informe o nome da empresa." if p.modo == "nome" else "Informe o tipo de negócio. Exemplo: farmácias.")
    if p.uf not in municipios():
        raise ErroBusca("Escolha o estado.")
    if p.cidade not in cidades(p.uf):
        raise ErroBusca("Escolha a cidade na lista.")
    if p.abrangencia not in ABRANGENCIAS:
        raise ErroBusca("Escolha a abrangência da busca.")


def _cidade(p: Parametros) -> list:
    return next(c for c in municipios()[p.uf]["cidades"] if c[0] == p.cidade)


def area_urbana(p: Parametros) -> dict:
    """Área que "Cidade inteira" divide em partes. O limite oficial do município inclui a zona rural (Cuiabá tem
    90 km de largura), então a área é estimada pela população, com 2.500 habitantes por km² em volta do centro."""
    _, populacao, *centro = _cidade(p)
    area = {"cidade": p.cidade}
    if centro:
        lat, lon = centro
        raio_km = min(25.0, max(2.5, math.sqrt(populacao / (math.pi * 2500)) * 1.1))
        dlat = raio_km / 111.2
        dlon = dlat / math.cos(math.radians(lat))
        area["centro"] = [lat, lon]
        area["limites"] = [lat - dlat, lat + dlat, lon - dlon, lon + dlon]      # sul, norte, oeste, leste
    return area


def montar_argumentos(p: Parametros) -> list:
    """Argumentos de kit/scripts/scrape.py. O termo vai depois de "--", pois é texto digitado."""
    validar(p)
    estado = municipios()[p.uf]
    onde = ", ".join(t for t in (p.bairro.strip(), p.cidade) if t)
    coordenadas = _cidade(p)[2:]
    por_nome = p.modo == "nome"         # basta o começo da lista: o Google põe a empresa procurada primeiro
    args = ["--lang", "pt", "--country", "br", *(["--depth", "1"] if por_nome else ABRANGENCIAS[p.abrangencia])]
    posicao = []
    if coordenadas and "--grid" not in args:
        posicao = [str(v) for v in coordenadas]
    else:               # sem coordenadas próprias, o kit consulta o OpenStreetMap
        args.append(f"--city={p.cidade}, {estado['nome']}, Brasil")
    if not p.emails:
        args.append("--no-email")
    if not p.redes:
        args.append("--no-socials")
    if p.so_telefone:
        args.append("--has-phone")
    if p.so_sem_site:
        args.append("--no-website")
    # "=" impede que latitude negativa ou texto começado por "-" seja lido como opção
    return [*args, "--", f"{p.tipo.strip()}{',' if por_nome else ' em'} {onde} - {p.uf}", *posicao]


def simplificar(texto) -> str:
    """Sem acentos e em minúsculas, para comparar e filtrar."""
    t = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def separar_por_nome(p: Parametros, r: "Resultado") -> "Resultado":
    """O Google completa a lista com empresas parecidas. Ficam só as que têm o nome procurado, em qualquer
    ordem e com ou sem espaços; se não houver nenhuma, ficam as mais parecidas, com um aviso."""
    palavras = set(re.findall(r"\w+", simplificar(p.tipo)))

    def confere(linha):
        nome = re.findall(r"\w+", simplificar(linha.get("title")))
        return palavras <= set(nome) or all(len(x) > 2 and x in "".join(nome) for x in palavras)

    iguais = [linha for linha in r.linhas if confere(linha)]
    if r.linhas and not iguais:
        r.mensagem = f"{r.mensagem} Nenhuma empresa tem exatamente esse nome. Estas são as mais parecidas.".strip()
    elif not r.linhas and r.situacao == "Concluída":
        r.mensagem = "Nenhuma empresa encontrada com esse nome. Confira a grafia ou use menos palavras."
    r.linhas = iguais or r.linhas[:PARECIDAS]
    return r


def avisar_so_nomes(r: "Resultado") -> "Resultado":
    """Às vezes o Google responde em um formato que o motor não lê, e dele só se aproveita o nome."""
    vazias = sum(not linha.get("phone") and not linha.get("address") for linha in r.linhas)
    if vazias and vazias * 2 >= len(r.linhas):
        r.mensagem = f"{r.mensagem} O Google não enviou telefone nem endereço. Repita a busca em alguns minutos.".strip()
    return r


# ---------------------------------------------------------------------- andamento
class Tradutor:
    """Transforma as linhas do kit em (texto em português, percentual ou None)."""

    def __init__(self, p: Parametros):
        self.fim_mapa = 100 - 25 * ((p.emails and not p.so_sem_site) + p.redes)
        self.passo = (1, 1)
        self.empresas = 0

    def __call__(self, linha: str):
        t = linha.strip()
        if m := re.match(r"status: \w+ .*?(\d+) places, (\d+)%", t):
            i, n = self.passo
            area = f"Área {i} de {n}: " if n > 1 else ""
            return (f"{area}{m[1]} empresas encontradas no Google Maps",
                    self.fim_mapa * (i - 1 + int(m[2]) / 100) / n)
        if t.startswith("status: pending"):
            return "Aguardando o motor de busca", None
        if m := re.match(r"(emails|socials): (\d+)/(\d+) checked", t):
            inicio = self.fim_mapa if m[1] == "emails" or self.fim_mapa == 75 else 75
            nome = "e-mails" if m[1] == "emails" else "redes sociais"
            return f"Procurando {nome} nos sites: {m[2]} de {m[3]}", inicio + 25 * int(m[2]) / max(1, int(m[3]))
        if m := re.match(r"▶ Cell (\d+)/(\d+)", t):
            self.passo = (int(m[1]), int(m[2]))
            return f"Pesquisando a área {m[1]} de {m[2]}", self.fim_mapa * (int(m[1]) - 1) / int(m[2])
        for inicio, texto in (("▶ No Chrome found", "Baixando o navegador de busca (cerca de 100 MB, só na primeira vez)"),
                              ("✓ Engine running", "Motor de busca pronto"),
                              ("✓ The engine is already", "Motor de busca pronto"),
                              ("▶ Geocoding", "Localizando a cidade no mapa"),
                              ("▶ Creating job", "Abrindo o Google Maps"),
                              ("⚠ Job failed", "A busca falhou. Nova tentativa em 1 minuto")):
            if t.startswith(inicio):
                return texto, None
        return None


_ERROS = (
    ("unusual-traffic page", "O Google limitou temporariamente as buscas feitas desta conexão. "
                             "Aguarde algumas horas antes de tentar de novo."),
    ("rate-limiting this IP", "O Google limitou temporariamente as buscas feitas desta conexão. "
                              "Aguarde algumas horas antes de tentar de novo."),
    ("could not start Chrome", "O navegador de busca não abriu. Instale ou atualize o Google Chrome e tente de novo."),
    ("Could not download Chrome", "Não foi possível baixar o navegador de busca. Verifique a internet ou instale o Google Chrome."),
    ("Could not resolve", "Não foi possível localizar a cidade no OpenStreetMap. Verifique a internet e tente de novo."),
    ("geocoding failed", "Não foi possível localizar a cidade no OpenStreetMap. Verifique a internet e tente de novo."),
    (f"Port {PORTA} is in use", f"A porta {PORTA} está ocupada por outro programa. Feche-o e tente de novo."),
    ("ERR_INTERNET_DISCONNECTED", "O computador está sem internet."),
    ("ERR_NAME_NOT_RESOLVED", "Não foi possível acessar o Google Maps. Verifique a internet."),
    ("Another `engine.py start`", "O motor de busca já está sendo iniciado. Aguarde um minuto e tente de novo."),
)


def explicar(texto: str, padrao: str) -> str:
    return next((msg for trecho, msg in _ERROS if trecho in texto), padrao)


# ---------------------------------------------------------------------- execução
def _python() -> str:
    """python.exe mesmo quando a janela roda em pythonw.exe, que não tem saída padrão."""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        exe = os.path.join(os.path.dirname(exe), "python.exe")
    return exe


def _opcoes_processo() -> dict:
    env = dict(os.environ, SCRAPER_PORT=PORTA, SCRAPER_NO_UPDATE_CHECK="1", PYTHONUNBUFFERED="1",
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    env.pop("SCRAPER_BASE_URL", None)
    env.pop("SCRAPER_API_KEY", None)
    return {"env": env, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def _ler_linhas(fluxo, fila):
    """O kit redesenha a mesma linha com \\r; cada redesenho vira um item da fila. None marca o fim."""
    dec, resto = codecs.getincrementaldecoder("utf-8")("replace"), ""
    while bloco := fluxo.read1(4096):
        *linhas, resto = re.split(r"[\r\n]", resto + dec.decode(bloco))
        for linha in linhas:
            fila.put(linha)
        if resto.lstrip().startswith(("status:", "emails:", "socials:")):  # linha ainda aberta, já útil
            fila.put(resto)
    fila.put(resto)
    fila.put(None)


def executar(p: Parametros, cancelar: threading.Event, progresso) -> Resultado:
    """Roda a busca até o fim (chame fora da thread da interface). Levanta ErroBusca se nada pôde ser obtido."""
    args = montar_argumentos(p)
    traduzir = Tradutor(p)
    registro = paths.subpasta("logs") / "ultima_busca.log"
    with tempfile.TemporaryDirectory(prefix="ativabuscaleads_", ignore_cleanup_errors=True) as tmp:
        saida = os.path.join(tmp, "resultado.json")
        progresso(("Iniciando o motor de busca", 0))
        opcoes = _opcoes_processo()
        opcoes["env"]["ATIVABUSCALEADS_AREA"] = json.dumps(area_urbana(p))
        proc = subprocess.Popen([_python(), MOTOR, saida, *args], cwd=tmp, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **opcoes)
        fila = queue.Queue()
        threading.Thread(target=_ler_linhas, args=(proc.stdout, fila), daemon=True).start()
        texto, limite = [], None
        try:
            with open(registro, "w", encoding="utf-8") as log:
                while True:
                    if cancelar.is_set() and limite is None:
                        limite = time.monotonic() + ESPERA_CANCELAR
                        progresso(("Cancelando e guardando o que já foi encontrado", None))
                        try:
                            proc.stdin.write(b"cancelar\n")
                            proc.stdin.flush()
                        except OSError:
                            pass        # o processo já terminou
                    if limite is not None and time.monotonic() > limite:
                        break
                    try:
                        linha = fila.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if linha is None:
                        break
                    if not linha.strip():
                        continue
                    log.write(linha + "\n")
                    log.flush()
                    if not linha.lstrip().startswith("status:"):
                        texto.append(linha)
                    if limite is None and (info := traduzir(linha)):
                        progresso(info)
            try:
                codigo = proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                codigo = None
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for fluxo in (proc.stdin, proc.stdout):
                try:
                    fluxo.close()
                except OSError:
                    pass
        r = _resultado("\n".join(texto), codigo, saida, cancelar.is_set(), registro)
        return avisar_so_nomes(separar_por_nome(p, r) if p.modo == "nome" else r)


def _resultado(texto, codigo, saida, cancelada, registro) -> Resultado:
    try:
        with open(saida, encoding="utf-8") as f:
            linhas = json.load(f)
    except (OSError, ValueError):
        linhas = None
    if codigo == 3 or (cancelada and linhas is None):
        return Resultado(linhas or [], "Cancelada", "Busca cancelada.")
    if linhas is None:
        raise ErroBusca(explicar(texto, f"A busca não foi concluída. Detalhes em {registro}."))
    if codigo:
        return Resultado(linhas, "Incompleta", explicar(
            texto, "Parte da região não foi pesquisada. Repita a busca mais tarde para completar."))
    return Resultado(linhas, "Concluída")


def parar_motor():
    """Encerra o motor em segundo plano (usado ao fechar o programa)."""
    if not (paths.KIT / ".engine" / "state.json").exists():
        return
    subprocess.Popen([_python(), MOTOR, "--parar"], cwd=paths.RAIZ, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_opcoes_processo())
