"""Inicia o motor do kit (kit/engine/serve.py) com um complemento, sem alterar os arquivos dele.

Quando só uma empresa atende à pesquisa, o Google Maps envia os dados dela em outro ponto da resposta, e o
kit guarda apenas o nome. Aqui esse ponto também é lido. Uso interno, chamado por motor_busca.py.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "kit", "engine"))

import paths  # noqa: E402
import browser  # noqa: E402

browser.HOME = str(paths.pasta_motor())
import details  # noqa: E402
import maps  # noqa: E402
import serve  # noqa: E402

_parse_batch, _collect = details.parse_batch, maps.collect


def parse_batch(corpo):
    empresas = _parse_batch(corpo)
    if empresas:
        return empresas
    try:
        grupos = details.dig(json.loads(corpo.split("\n", 1)[-1] if corpo.startswith(")]}'") else corpo), (0, 1))
        fichas = [details.dig(g, (14,)) for g in grupos or ()]
        empresas = [details.parse_entity(f) for f in fichas if isinstance(f, list)]
    except (ValueError, TypeError, IndexError, AttributeError):     # formato inesperado: vale o que o kit leu
        return []
    return [e for e in empresas if e.get("title")]


def collect(page, url, **opcoes):
    respostas = maps.Batches(page)
    try:
        empresas, motivo, numeros = _collect(page, url, **opcoes)
        if motivo == "single":      # o Google abriu a ficha direto, e o kit não chegou a ler a resposta
            limite = time.monotonic() + 5
            while not (fichas := respostas.drain()) and time.monotonic() < limite:
                time.sleep(0.3)     # a resposta pode ainda não estar disponível para leitura
            empresas = fichas[:1] or empresas
        return empresas, motivo, numeros
    finally:
        respostas.close()


details.parse_batch, maps.collect = parse_batch, collect

if __name__ == "__main__":
    serve.main()
