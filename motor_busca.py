"""Processo separado que executa o google-maps-scraper-kit (pasta kit, sem alterações).

Uso interno, chamado por busca.py:  python motor_busca.py saida.json <argumentos de kit/scripts/scrape.py>
                                    python motor_busca.py --parar

O andamento sai na saída padrão. Uma linha na entrada padrão, ou o fechamento dela (o programa foi
fechado), cancela a busca e grava o que já foi encontrado. Código 3 = busca cancelada.
"""
import _thread
import json
import os
import sys
import threading

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kit")
sys.path.insert(0, os.path.join(KIT, "scripts"))

import engine  # noqa: E402
import scrape  # noqa: E402


def limpar_motor():
    """O motor é só deste programa: o que ficou nele é de buscas encerradas, e os leads já estão no SQLite."""
    try:
        for job in json.loads(scrape.req("GET", "/api/v1/jobs")[1]) or []:
            scrape.req("DELETE", f"/api/v1/jobs/{job['ID']}")
    except Exception as exc:  # noqa: BLE001 - faxina: nunca impede a busca
        print(f"  (limpeza do motor: {exc})")


def vigiar_cancelamento():
    sys.stdin.readline()
    _thread.interrupt_main()


def salvar_parciais(saida):
    linhas = list(scrape.SALVAGE["rows"])
    if scrape.CURRENT_JOB:
        try:
            linhas = scrape.dedupe(linhas + (scrape.download_rows_or_none(scrape.CURRENT_JOB) or []))
        except Exception as exc:  # noqa: BLE001
            print(f"  (sem resultados parciais: {exc})")
    for linha in linhas:
        linha["website"] = scrape.clean_website(linha.get("website", ""))
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(linhas, f, ensure_ascii=False)


def main():
    if sys.argv[1:] == ["--parar"]:
        return engine.stop(quiet=True)
    saida, argumentos = sys.argv[1], sys.argv[2:]
    threading.Thread(target=vigiar_cancelamento, daemon=True).start()
    try:
        engine.start()
        limpar_motor()
        sys.argv = ["scrape.py", "--full", "--out", saida, *argumentos]
        try:
            scrape.main()
        finally:
            sys.stdout.flush()
    except KeyboardInterrupt:
        salvar_parciais(saida)
        limpar_motor()
        sys.stdout.flush()
        os._exit(3)     # sem esperar as visitas a sites que ainda estejam em andamento
    limpar_motor()


if __name__ == "__main__":
    main()
