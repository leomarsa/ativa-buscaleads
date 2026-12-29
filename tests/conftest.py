"""Motor falso na porta do programa: os testes passam pelo kit de verdade, sem acessar o Google."""
import csv
import io
import json
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import acesso  # noqa: E402
import busca  # noqa: E402
import conexao  # noqa: E402
import database  # noqa: E402

EMPRESAS = [
    {"place_id": "p1", "title": "Farmácia Central", "phone": "(65) 3322-1100", "website": "", "category": "Farmácia",
     "address": "Av. Getúlio Vargas, 100 - Centro, Cuiabá - MT", "review_rating": "4.6", "review_count": "210",
     "latitude": "-15.59", "longitude": "-56.09", "link": "https://www.google.com/maps/place/p1"},
    {"place_id": "p2", "title": "=Drogaria Ação", "phone": "+55 65 99999-0000", "website": "", "category": "Drogaria",
     "address": "Rua B, 20, Cuiabá - MT", "review_rating": "0", "review_count": "", "latitude": "", "longitude": "",
     "link": "https://www.google.com/maps/place/p2"},
    {"place_id": "p3", "title": "Farma Sem Fone", "phone": "", "website": "", "category": "Farmácia",
     "address": "Rua C, 30, Cuiabá - MT", "review_rating": "3.9", "review_count": "12", "latitude": "-15.6",
     "longitude": "-56.1", "link": ""},
]


class MotorFalso:
    def __init__(self):
        self.jobs, self.pedidos, self.modo = {}, [], "ok"


@pytest.fixture(autouse=True)
def internet(monkeypatch):
    """Nenhum teste consulta a internet de verdade. internet[0] é o que o programa encontra."""
    estado = [conexao.CONECTADA]
    monkeypatch.setattr(conexao, "verificar", lambda: estado[0])
    return estado


@pytest.fixture
def motor(monkeypatch):
    estado = MotorFalso()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _r(self, codigo, corpo=b""):
            corpo = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
            self.send_response(codigo)
            self.send_header("X-Engine", "gmskit-engine/teste")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            partes = self.path.strip("/").split("/")
            if len(partes) == 3:
                return self._r(200, [{"ID": j} for j in estado.jobs] or None)
            job = estado.jobs.get(partes[3])
            if job is None:
                return self._r(404)
            if partes[-1] == "download":
                saida = io.StringIO()
                w = csv.DictWriter(saida, EMPRESAS[0].keys())
                w.writeheader()
                w.writerows(EMPRESAS)
                return self._r(200, saida.getvalue().encode())
            job["n"] += 1
            pronto = job["n"] > 1 and estado.modo != "lento"
            erro = "Google answered with its unusual-traffic page" if estado.modo == "bloqueio" else ""
            self._r(200, {"ID": partes[3], "Status": "ok" if pronto else "working", "Error": erro if pronto else "",
                          "Progress": {"keywords_total": 1, "keywords_done": 0, "places": 3, "percent": 50}})

        def do_POST(self):
            estado.pedidos.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            jid = str(uuid.uuid4())
            estado.jobs[jid] = {"n": 0}
            self._r(201, {"id": jid})

        def do_DELETE(self):
            estado.jobs.pop(self.path.split("/")[-1], None)
            self._r(200, {})

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), H)
    monkeypatch.setattr(busca, "PORTA", str(servidor.server_address[1]))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield estado
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def banco(tmp_path, monkeypatch):
    monkeypatch.setenv("ATIVABUSCALEADS_DADOS", str(tmp_path / "data"))
    acesso.sair()
    acesso._erros.clear()
    yield database.inicializar()
    acesso.sair()
    database.fechar()


@pytest.fixture
def cofre_falso(monkeypatch):
    """Troca a proteção do Windows por uma inversão, para os testes rodarem em qualquer sistema."""
    import cofre
    monkeypatch.setattr(cofre, "_dpapi", lambda dados, proteger, entropia: dados[::-1])


@pytest.fixture
def evolution():
    """Evolution API falsa em 127.0.0.1: nenhuma mensagem real é enviada."""
    estado = EvolutionFalsa()
    yield estado
    estado.servidor.shutdown()
    estado.servidor.server_close()


class EvolutionFalsa:
    CHAVE = "chave-de-teste"
    PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    def __init__(self):
        self.com_whatsapp = set()
        self.guardadas, self.guardar = [], True         # banco de mensagens do servidor
        self.instancias, self.pedidos, self.resposta_envio = {}, [], (201, {"key": {"id": "MSG1"}, "status": "PENDING"})
        dono = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _tratar(self):
                corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                corpo = json.loads(corpo) if corpo else None
                dono.pedidos.append((self.command, self.path, corpo))
                codigo, d = dono.responder(self.command, self.path, corpo) if self.headers.get("apikey") == dono.CHAVE \
                    else (401, {"status": 401, "error": "Unauthorized"})
                d = json.dumps(d).encode()
                self.send_response(codigo)
                self.send_header("Content-Length", str(len(d)))
                self.end_headers()
                self.wfile.write(d)

            do_GET = do_POST = do_PUT = do_DELETE = _tratar

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def responder(self, metodo, caminho, corpo):
        partes = caminho.strip("/").split("/")
        nome = partes[-1]
        if caminho == "/":
            return 200, {"status": 200, "message": "Welcome", "version": "2.3.7"}
        if partes[1] == "fetchInstances":
            return 200, [{"name": n, "connectionStatus": e, "ownerJid": "5565999990001@s.whatsapp.net", "profileName": "Teste",
                          "integration": "WHATSAPP-BAILEYS"} for n, e in self.instancias.items()]
        if partes[1] == "create":
            self.instancias[corpo["instanceName"]] = "close"
            return 201, {"instance": {"instanceName": corpo["instanceName"]}}
        if nome not in self.instancias:
            return 404, {"response": {"message": [f'The "{nome}" instance does not exist']}}
        if partes[1] == "connect":
            return 200, {"pairingCode": "ABCD1234", "base64": "data:image/png;base64," + self.PNG}
        if partes[1] == "connectionState":
            return 200, {"instance": {"instanceName": nome, "state": self.instancias[nome]}}
        if partes[1] == "whatsappNumbers":
            return 200, [{"jid": n + "@s.whatsapp.net", "exists": n in self.com_whatsapp, "number": n} for n in corpo["numbers"]]
        if partes[1] in ("sendText", "sendMedia"):
            codigo, d = self.resposta_envio
            if codigo == 201 and self.guardar:
                mid = f"MSG{len(self.guardadas) + 1}"
                self.guardadas.append({"key": {"id": mid, "fromMe": True, "remoteJid": corpo["number"] + "@s.whatsapp.net"},
                                       "message": {"conversation": "enviada"}, "messageTimestamp": int(time.time())})
                d = {"key": {"id": mid}, "status": "PENDING"}
            return codigo, d
        if partes[1] == "findMessages":
            return 200, self._procurar(corpo)
        if partes[1] == "delete":
            del self.instancias[nome]
        elif partes[1] == "logout":
            self.instancias[nome] = "close"
        return 200, {}

    def _procurar(self, corpo):
        onde, por_pagina = corpo["where"], 2                # páginas pequenas, para o teste passar por mais de uma
        r = [m for m in self.guardadas if (onde.get("key") or {}).get("id") in (None, m["key"]["id"])]
        periodo = onde.get("messageTimestamp")
        if periodo:
            de, ate = (datetime.fromisoformat(periodo[k]).timestamp() for k in ("gte", "lte"))
            r = [m for m in r if de <= m["messageTimestamp"] <= ate]
        i = (corpo["page"] - 1) * por_pagina
        return {"messages": {"total": len(r), "pages": -(-len(r) // por_pagina), "currentPage": corpo["page"],
                             "records": r[i:i + por_pagina]}}

    def responde(self, numero, texto, quando=None, **chave):
        self.guardadas.append({"key": {"id": f"R{len(self.guardadas)}", "fromMe": False, "remoteJid": numero + "@s.whatsapp.net", **chave},
                               "message": {"conversation": texto}, "messageTimestamp": int(quando or time.time())})
