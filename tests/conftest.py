"""Motor falso na porta do programa: os testes passam pelo kit de verdade, sem acessar o Google."""
import csv
import io
import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import busca  # noqa: E402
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
    yield database.inicializar()
    database.fechar()
