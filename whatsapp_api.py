"""Cliente da Evolution API v2 (WhatsApp Connect), reaproveitado do AtivaLICITEI.

A chave vai no cabeçalho "apikey" e nunca aparece em mensagens de erro. HTTPS é obrigatório fora da rede local.
"""
import base64
import ipaddress
import re
from datetime import datetime, timedelta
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

    def enviar_imagem(self, instancia: str, numero: str, jpg: bytes, legenda: str) -> str:
        d = self._req("POST", f"/message/sendMedia/{quote(validar_instancia(instancia))}",
                      {"number": numero, "mediatype": "image", "mimetype": "image/jpeg", "caption": legenda,
                       "media": base64.b64encode(jpg).decode(), "fileName": "imagem.jpg"}, timeout=90)
        return str((d.get("key") or {}).get("id") or "")

    def enviar_documento(self, instancia: str, numero: str, pdf: bytes, nome: str, legenda: str) -> str:
        d = self._req("POST", f"/message/sendMedia/{quote(validar_instancia(instancia))}",
                      {"number": numero, "mediatype": "document", "mimetype": "application/pdf", "caption": legenda,
                       "media": base64.b64encode(pdf).decode(), "fileName": nome}, timeout=90)
        return str((d.get("key") or {}).get("id") or "")

    # ------------------------------------------------------------ mensagens guardadas no servidor
    def _buscar(self, instancia: str, onde: dict, pagina: int = 1) -> tuple:
        """(registros, total de páginas) do banco de mensagens do servidor."""
        d = self._req("POST", f"/chat/findMessages/{quote(validar_instancia(instancia))}",
                      {"where": onde, "page": pagina, "offset": 100}, timeout=60)
        m = d.get("messages") if isinstance(d, dict) else None
        if not isinstance(m, dict) or not isinstance(m.get("records"), list):
            raise ErroEvolution("O servidor não devolveu as mensagens recebidas.")
        return [r for r in m["records"] if isinstance(r, dict)], int(m.get("pages") or 0)

    def mensagem_guardada(self, instancia: str, mensagem_id: str) -> bool:
        return bool(mensagem_id) and any((r.get("key") or {}).get("id") == mensagem_id
                                         for r in self._buscar(instancia, {"key": {"id": mensagem_id}})[0])

    def recebidas(self, instancia: str, desde: datetime, ate: datetime) -> list:
        """Mensagens recebidas no período, sem grupos: [{id, numero, texto, em}]. Horários do computador.

        numero fica vazio quando o WhatsApp só informou o identificador oculto (LID) do contato.
        """
        r, inicio = {}, desde
        while inicio < ate:                                 # um dia por vez, para nenhuma consulta ficar grande demais
            fim = min(inicio + timedelta(days=1), ate)
            onde = {"messageTimestamp": {"gte": _iso(inicio), "lte": _iso(fim + timedelta(seconds=1))}}
            pagina = paginas = 1
            while pagina <= paginas:
                registros, paginas = self._buscar(instancia, onde, pagina)
                if paginas > MAX_PAGINAS:
                    raise ErroEvolution("O servidor tem mensagens demais neste período para conferir as respostas.")
                for m in map(_recebida, registros):
                    if m:
                        r[m["id"]] = m
                pagina += 1
            inicio = fim
        return list(r.values())


MAX_PAGINAS = 100


def _iso(quando: datetime) -> str:
    return quando.astimezone().isoformat(timespec="seconds")


def _recebida(r: dict):
    chave = r.get("key") if isinstance(r.get("key"), dict) else {}
    jid = str(chave.get("remoteJid") or "")
    if chave.get("fromMe") or not chave.get("id") or not jid.endswith(("@s.whatsapp.net", "@lid")):
        return None
    opcoes = (jid, chave.get("remoteJidAlt"), chave.get("senderPn"))
    numero = next((str(j).split("@")[0].split(":")[0] for j in opcoes if str(j or "").endswith("@s.whatsapp.net")), "")
    try:
        em = datetime.fromtimestamp(int(r.get("messageTimestamp")))
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    return {"id": str(chave["id"]), "numero": numero, "texto": _texto(r.get("message")), "em": em}


def _texto(m, nivel=0) -> str:
    """Texto ou legenda, ou o tipo da mensagem entre colchetes (áudio, figurinha)."""
    if not isinstance(m, dict) or nivel > 4:
        return "[mensagem sem texto]"
    if isinstance(m.get("conversation"), str) and m["conversation"]:
        return m["conversation"]
    for v in m.values():
        if isinstance(v, dict):
            for c in ("text", "caption", "selectedDisplayText"):
                if isinstance(v.get(c), str) and v[c]:
                    return v[c]
            if isinstance(v.get("message"), dict):          # mensagem temporária ou de visualização única
                return _texto(v["message"], nivel + 1)
    return next((f"[{n}]" for t, n in (("audioMessage", "áudio"), ("imageMessage", "imagem"), ("videoMessage", "vídeo"),
                                       ("stickerMessage", "figurinha"), ("documentMessage", "documento"),
                                       ("reactionMessage", "reação")) if t in m), "[mensagem sem texto]")
