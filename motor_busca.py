"""Processo separado que executa o google-maps-scraper-kit (pasta kit, sem alterações).

Uso interno, chamado por busca.py:  python motor_busca.py saida.json <argumentos de kit/scripts/scrape.py>
                                    python motor_busca.py --parar

No programa instalado, este arquivo é o AtivaBuscaMotor.exe. Como ali não existe python.exe, o kit inicia o motor
com o próprio executável, passando o caminho de motor_servidor.py: nesse caso ele assume o papel do motor.

O andamento sai na saída padrão. Uma linha na entrada padrão, ou o fechamento dela (o programa foi
fechado), cancela a busca e grava o que já foi encontrado. Código 3 = busca cancelada.
"""
import _thread
import json
import os
import sys
import threading
import unicodedata

RAIZ = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(RAIZ, "kit")
sys.path.insert(0, os.path.join(KIT, "scripts"))

sys.path.insert(0, os.path.join(KIT, "engine"))

import paths  # noqa: E402
import browser  # noqa: E402

browser.HOME = str(paths.pasta_motor())     # antes de importar engine, que copia este valor
import engine  # noqa: E402
import scrape  # noqa: E402

SERVIDOR = os.path.join(RAIZ, "motor_servidor.py")


def usar_motor_com_ficha():
    """Troca o serve.py do kit pelo motor_servidor.py, que também lê a ficha quando só há uma empresa.
    Um motor deixado por uma versão anterior do programa ainda é o serve.py: encerra esse antes."""
    pid = (engine.read_state() or {}).get("pid")
    if pid and os.path.normcase(engine.SERVE) in os.path.normcase(engine.command_line(pid) or ""):
        engine.stop(quiet=True)
    engine.SERVE = SERVIDOR


def limpar_motor():
    """O motor é só deste programa: o que ficou nele é de buscas encerradas, e os leads já estão no SQLite."""
    try:
        for job in json.loads(scrape.req("GET", "/api/v1/jobs")[1]) or []:
            scrape.req("DELETE", f"/api/v1/jobs/{job['ID']}")
    except Exception as exc:  # noqa: BLE001 - faxina: nunca impede a busca
        print(f"  (limpeza do motor: {exc})")


def simplificar(texto):
    t = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def ajustar_area(area):
    """Em "Cidade inteira", usa a área urbana calculada por busca.py e separa as cidades vizinhas pelo endereço.
    Troca duas funções do kit em memória; os arquivos dele não mudam."""
    if "limites" in area:
        centro = tuple(str(v) for v in area["centro"])
        scrape.geocode = lambda lugar, with_bbox=False: centro + ((area["limites"],) if with_bbox else ())
    dentro, cidade = scrape.in_bbox, simplificar(area["cidade"])
    scrape.in_bbox = lambda linha, limites, margin=0.10: (
        cidade in simplificar(linha["address"]) if linha.get("address") else dentro(linha, limites, margin))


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
    if paths.INSTALADO and sys.argv[1:2] == [SERVIDOR]:
        import motor_servidor
        sys.argv = sys.argv[1:]
        return motor_servidor.serve.main()
    usar_motor_com_ficha()
    if sys.argv[1:] == ["--parar"]:
        return engine.stop(quiet=True)
    saida, argumentos = sys.argv[1], sys.argv[2:]
    ajustar_area(json.loads(os.environ["ATIVABUSCALEADS_AREA"]))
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
