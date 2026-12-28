"""Clima (Open-Meteo) e dólar (AwesomeAPI, com a PTAX do Banco Central como alternativa) para o Dashboard.

Fontes gratuitas; a chave da AwesomeAPI é opcional. Roda em segundo plano: não acessa o SQLite nem o Tkinter. Valor ausente não é inventado.
"""
from datetime import date, datetime, timedelta

import requests

WMO = {     # código da Organização Meteorológica Mundial -> (descrição, desenho)
    0: ("Céu limpo", "sol"), 1: ("Predominantemente limpo", "sol"), 2: ("Parcialmente nublado", "parcial"),
    3: ("Nublado", "nuvem"), 45: ("Nevoeiro", "nevoa"), 48: ("Nevoeiro com geada", "nevoa"), 51: ("Garoa fraca", "chuva"),
    53: ("Garoa moderada", "chuva"), 55: ("Garoa intensa", "chuva"), 61: ("Chuva fraca", "chuva"),
    63: ("Chuva moderada", "chuva"), 65: ("Chuva forte", "chuva"), 80: ("Pancadas de chuva fracas", "chuva"),
    81: ("Pancadas de chuva", "chuva"), 82: ("Pancadas de chuva fortes", "chuva"), 95: ("Trovoadas", "tempestade"),
    96: ("Trovoadas com granizo", "tempestade"), 99: ("Trovoadas com granizo forte", "tempestade"),
}


class ErroFonte(Exception):
    pass


def _json(url, params=None, cabecalhos=None):
    try:
        r = requests.get(url, params=params, timeout=(5, 12), allow_redirects=False,
                         headers={"User-Agent": "AtivaBuscaLEADs", **(cabecalhos or {})})
        if r.status_code == 200:
            return r.json()
    except requests.RequestException:
        raise ErroFonte("Sem conexão com a fonte.") from None
    except ValueError:
        raise ErroFonte("A fonte devolveu uma resposta inválida.") from None
    raise ErroFonte(f"Fonte indisponível (HTTP {r.status_code}).")


def num(valor, casas=2) -> str:
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def clima(latitude: float, longitude: float) -> dict:
    d = _json("https://api.open-meteo.com/v1/forecast", {
        "latitude": latitude, "longitude": longitude, "timezone": "auto", "forecast_days": 1,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day",
        "daily": "temperature_2m_max,temperature_2m_min"})
    try:
        a, dia = d["current"], d["daily"]
        condicao, desenho = WMO.get(a["weather_code"], ("Condição não informada", "nuvem"))
        return {"valor": f"{num(a['temperature_2m'], 0)} °C", "desenho": desenho, "dia": bool(a["is_day"]),
                "detalhe": f"{condicao} · sensação {num(a['apparent_temperature'], 0)} °C\n"
                           f"mín {num(dia['temperature_2m_min'][0], 0)}° · máx {num(dia['temperature_2m_max'][0], 0)}° · "
                           f"umidade {num(a['relative_humidity_2m'], 0)} %",
                "fonte": "Open-Meteo"}
    except (KeyError, TypeError, ValueError, IndexError):
        raise ErroFonte("Clima sem dados no momento.") from None


def dolar(fonte: str = "awesomeapi", chave: str = "") -> dict:
    """Usa a fonte escolhida e, se ela falhar, a outra. O resultado diz qual foi usada."""
    ordem = [lambda: _awesome(chave), _ptax]
    if fonte == "ptax":
        ordem.reverse()
    try:
        return ordem[0]()
    except ErroFonte:
        return ordem[1]()


def _awesome(chave: str) -> dict:
    cabecalhos = {"x-api-key": chave} if chave else None
    base = "https://economia.awesomeapi.com.br/json"
    try:
        q = _json(f"{base}/last/USD-BRL", cabecalhos=cabecalhos)["USDBRL"]
        r = {"valor": f"R$ {num(float(q['bid']), 4)}", "variacao": float(q["pctChange"]),
             "detalhe": f"Cotação de mercado (indicativa)\nmáx {num(float(q['high']), 4)} · mín {num(float(q['low']), 4)} · "
                        f"ref. {datetime.strptime(q['create_date'], '%Y-%m-%d %H:%M:%S'):%d/%m/%Y %H:%M}",
             "titulo": "Dólar comercial (USD/BRL)", "fonte": "AwesomeAPI", "serie": []}
    except (KeyError, TypeError, ValueError):
        raise ErroFonte("Dólar sem cotação no momento.") from None
    try:
        r["serie"] = [float(p["bid"]) for p in reversed(_json(f"{base}/daily/USD-BRL/30", cabecalhos=cabecalhos))]
    except (ErroFonte, KeyError, TypeError, ValueError):
        pass                            # sem histórico, só o gráfico some
    return r


def _ptax() -> dict:
    hoje = date.today()
    d = _json("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
              "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)",
              {"@dataInicial": f"'{hoje - timedelta(days=30):%m-%d-%Y}'", "@dataFinalCotacao": f"'{hoje:%m-%d-%Y}'",
               "$format": "json"})
    try:
        linhas = sorted(d["value"], key=lambda v: v["dataHoraCotacao"])
        serie = [float(v["cotacaoVenda"]) for v in linhas]
        ref = datetime.strptime(linhas[-1]["dataHoraCotacao"][:16], "%Y-%m-%d %H:%M")
        return {"valor": f"R$ {num(serie[-1], 4)}", "variacao": (serie[-1] / serie[-2] - 1) * 100 if len(serie) > 1 else None,
                "detalhe": f"Taxa oficial PTAX (venda)\nref. {ref:%d/%m/%Y %H:%M}", "titulo": "Dólar PTAX (USD/BRL)",
                "fonte": "Banco Central", "serie": serie}
    except (KeyError, TypeError, ValueError, IndexError):
        raise ErroFonte("Dólar sem cotação no momento.") from None
