"""Cliente da Evolution API v2 (WhatsApp Connect), reaproveitado do AtivaLICITEI.

A chave vai no cabeçalho "apikey" e nunca aparece em mensagens de erro. HTTPS é obrigatório fora da rede local.
"""
import ipaddress
import re
from urllib.parse import quote, urlparse

import requests

ESTADOS = {"open": "Conectado", "connecting": "Conectando", "close": "Desconectado", "closed": "Desconectado",
           "refused": "Recusado"}


class ErroEvolution(Exception):
    """incerto=True: o servidor pode ter executado o pedido, apesar do erro."""

    def __init__(self, mensagem, incerto=False):
        super().__init__(mensagem)
        self.incerto = incerto


# ------------------------------------------------------------ validações
def _host_local(host: str) -> bool:
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


def validar_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        raise ErroEvolution("Informe a URL da Evolution API.")
    try:
        p = urlparse(url)
        host = p.hostname
    except ValueError:
        host = None
    if not host or p.scheme not in ("http", "https"):
        raise ErroEvolution("URL inválida. Exemplo: https://evolution.seudominio.com.br")
    if p.username or p.password:
        raise ErroEvolution("Não coloque usuário e senha na URL. Use o campo API Key.")
    if p.query or p.fragment:
        raise ErroEvolution("A URL do servidor não deve ter parâmetros (?…) nem #.")
    if p.scheme == "http" and not _host_local(host.lower()):
        raise ErroEvolution("Use HTTPS: sem ele a API Key iria sem criptografia. HTTP só é aceito na rede local.")
    return url


def validar_instancia(nome: str) -> str:
    nome = (nome or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,59}", nome):
        raise ErroEvolution("Informe o nome da instância com letras, números, ponto, hífen ou sublinhado, sem espaços.")
    return nome


def normalizar_numero(numero: str) -> str:
    """Somente dígitos, com DDI. Número brasileiro sem DDI (10 ou 11 dígitos) recebe 55."""
    internacional = (numero or "").strip().startswith(("+", "00"))
    dig = re.sub(r"\D", "", numero or "")
    if dig.startswith("00"):
        dig = dig[2:]
    if len(dig) in (10, 11) and not internacional:
        dig = "55" + dig
    if not 10 <= len(dig) <= 15:
        raise ErroEvolution("Número de WhatsApp inválido. Use DDI + DDD + número (ex.: 5565999998888).")
    return dig


def formatar_numero(numero: str) -> str:
    d = re.sub(r"\D", "", numero or "")
    if d.startswith("55") and len(d) in (12, 13):
        return f"+55 ({d[2:4]}) {d[4:-4]}-{d[-4:]}"
    return f"+{d}" if d else ""


def nome_estado(estado: str) -> str:
    return ESTADOS.get((estado or "").lower(), estado or "Não verificado")


# ------------------------------------------------------------ cliente
class ClienteEvolution:
    def __init__(self, url: str, chave: str, timeout: int = 20):
        self.url, self._chave, self.timeout = validar_url(url), chave, timeout

    def _req(self, metodo: str, caminho: str, corpo=None, timeout=None):
        try:
            # sem redirecionar: a chave não pode seguir para outro endereço
            r = requests.request(metodo, self.url + caminho, json=corpo, timeout=timeout or self.timeout,
                                 allow_redirects=False, headers={"apikey": self._chave, "Accept": "application/json",
                                                                 "User-Agent": "AtivaBuscaLEADs"})
        except requests.exceptions.SSLError:
            raise ErroEvolution("O certificado HTTPS do servidor Evolution não é válido.") from None
        except requests.exceptions.ConnectTimeout:
            raise ErroEvolution("O servidor Evolution não respondeu dentro do tempo limite.") from None
        except requests.exceptions.Timeout:
            raise ErroEvolution("O servidor Evolution não respondeu dentro do tempo limite.", incerto=True) from None
        except requests.exceptions.RequestException:
            raise ErroEvolution("Não foi possível falar com o servidor Evolution. Verifique a URL e a internet.",
                                incerto=True) from None
        if 200 <= r.status_code < 300:
            if not r.content:
                return {}
            try:
                return r.json()
            except ValueError:
                raise ErroEvolution("O servidor não respondeu como uma Evolution API. Confira a URL.", incerto=True) from None
        raise self._erro(r)

    @staticmethod
    def _erro(r) -> ErroEvolution:
        st = r.status_code
        try:
            d = r.json()
            resposta = d.get("response")
            det = (resposta.get("message") if isinstance(resposta, dict) else None) or d.get("message") or d.get("error") or ""
        except (ValueError, AttributeError):
            det = ""
        if isinstance(det, list) and any(isinstance(m, dict) and m.get("exists") is False for m in det):
            return ErroEvolution("Este número não tem WhatsApp.")
        if isinstance(det, list):
            det = "; ".join(str(m) for m in det)
        det = f" ({str(det)[:300]})" if det else ""
        if st == 401:
            return ErroEvolution("API Key recusada pelo servidor Evolution (HTTP 401).")
        if 300 <= st < 400:
            return ErroEvolution(f"O servidor redirecionou para outro endereço (HTTP {st}). Informe a URL final.")
        if st == 404:
            return ErroEvolution(f"Não encontrado (HTTP 404){det}. Confira a URL e o nome da instância.")
        if st == 429:
            return ErroEvolution("O servidor atingiu o limite de requisições (HTTP 429). Tente mais tarde.")
        if st >= 500:
            return ErroEvolution(f"Erro no servidor Evolution (HTTP {st}){det}.", incerto=True)
        return ErroEvolution(f"Pedido recusado pelo servidor (HTTP {st}){det}.")

    # ------------------------------------------------------------ servidor e instâncias
    def verificar(self) -> str:
        """Confirma que o endereço é de uma Evolution API e devolve a versão."""
        d = self._req("GET", "/")
        if not isinstance(d, dict) or "version" not in d:
            raise ErroEvolution("O endereço respondeu, mas não parece ser uma Evolution API.")
        return str(d["version"] or "")

    def instancias(self) -> list:
        d = self._req("GET", "/instance/fetchInstances")
        if not isinstance(d, list):
            raise ErroEvolution("O servidor não devolveu a lista de instâncias. É preciso a API v2.")
        saida = []
        for i in d:
            inst = i.get("instance", i) if isinstance(i, dict) else {}
            nome = inst.get("instanceName") or inst.get("name")
            if nome:
                dono = (inst.get("ownerJid") or inst.get("owner") or inst.get("number") or "").split("@")[0].split(":")[0]
                saida.append({"nome": nome, "estado": inst.get("connectionStatus") or inst.get("status") or "",
                              "numero": re.sub(r"\D", "", dono), "perfil": inst.get("profileName") or "",
                              "integracao": inst.get("integration") or ""})
        return saida

    def criar_instancia(self, nome: str):
        self._req("POST", "/instance/create", {
            "instanceName": validar_instancia(nome), "integration": "WHATSAPP-BAILEYS", "qrcode": True, "rejectCall": False,
            "groupsIgnore": True, "alwaysOnline": False, "readMessages": False, "readStatus": False,
            "syncFullHistory": False}, timeout=40)

    def conectar(self, nome: str) -> dict:
        """Gera o QR Code: {"conectado", "png" (base64), "pareamento"}."""
        d = self._req("GET", f"/instance/connect/{quote(validar_instancia(nome))}")
        if (d.get("instance") or {}).get("state") == "open":
            return {"conectado": True, "png": "", "pareamento": ""}
        return {"conectado": False, "png": (d.get("base64") or "").split(",")[-1], "pareamento": d.get("pairingCode") or ""}

    def estado(self, nome: str) -> str:
        d = self._req("GET", f"/instance/connectionState/{quote(validar_instancia(nome))}")
        return str((d.get("instance") or d).get("state") or "")

    def reiniciar(self, nome: str):
        # a rota mudou de PUT para POST ao longo da v2
        caminho = f"/instance/restart/{quote(validar_instancia(nome))}"
        try:
            self._req("POST", caminho)
        except ErroEvolution as exc:
            if "HTTP 404" not in str(exc):
                raise
            self._req("PUT", caminho)

    def desconectar(self, nome: str):
        self._req("DELETE", f"/instance/logout/{quote(validar_instancia(nome))}")

    def excluir_instancia(self, nome: str):
        self._req("DELETE", f"/instance/delete/{quote(validar_instancia(nome))}")

    # ------------------------------------------------------------ mensagens
    def verificar_numeros(self, instancia: str, numeros: list) -> dict:
        """{número: tem WhatsApp}, sem enviar mensagem. Número que o servidor não respondeu fica de fora."""
        d = self._req("POST", f"/chat/whatsappNumbers/{quote(validar_instancia(instancia))}", {"numbers": numeros}, timeout=60)
        if not isinstance(d, list):
            raise ErroEvolution("O servidor não devolveu a verificação dos números.")
        return {i["number"]: i["exists"] for i in d
                if isinstance(i, dict) and i.get("number") in numeros and isinstance(i.get("exists"), bool)}

    def enviar_texto(self, instancia: str, numero: str, texto: str) -> str:
        d = self._req("POST", f"/message/sendText/{quote(validar_instancia(instancia))}",
                      {"number": numero, "text": texto, "linkPreview": False})
        return str((d.get("key") or {}).get("id") or "")
