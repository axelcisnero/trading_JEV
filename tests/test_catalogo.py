"""El catálogo de nombres: de «Nvidia» a NVDA sin adivinar.

Medido el 29-12-2026 contra las 100 acciones más negociadas de verdad, la tabla de 33 alias
escrita a mano acertaba el 6 %: 92 de cada 100 empresas que una noticia podía nombrar se
descartaban con «no sé con qué símbolo cotiza», y el trabajo de leer esas noticias se tiraba.
Con el catálogo del bróker son el 96 %, y ninguna resuelta mal.

Nada de aquí sale a la red: el índice se pasa a mano.
"""
import catalogo
import explorador


def test_el_nombre_se_lee_como_lo_escribe_una_noticia():
    """«Nvidia Corporation» y «Nvidia» son la misma empresa para quien pega un titular."""
    assert catalogo.normalizar("NVIDIA Corporation") == "nvidia"
    assert catalogo.normalizar("Apple Inc.") == "apple"
    assert catalogo.normalizar("Vipshop Holdings Limited") == "vipshop"
    assert catalogo.normalizar("Ford Motor Company") == "ford motor"


def test_la_accion_gana_a_sus_propios_bonos():
    """Cuando una noticia dice «Ford» no habla del bono al 6,5 % que vence en 2062.

    Casi todos los empates del catálogo son de este tipo: la acción choca con sus propios
    bonos, warrants y preferentes, que llevan el mismo nombre de empresa delante. Antes de
    resolverlos así, esto se llevaba por delante a Ford, Strategy, Trump Media y AGNC.
    """
    indice = catalogo._construir([
        {"symbol": "F", "name": "Ford Motor Company"},
        {"symbol": "F.PRD", "name": "Ford Motor Company 6.500% Notes due August 15, 2062"},
        {"symbol": "F.PRC", "name": "Ford Motor Company 6.000% Notes due December 1, 2059"},
    ])
    assert indice["ford motor"] == "F"


def test_un_empate_de_verdad_no_se_resuelve():
    """Dos empresas DISTINTAS con el mismo nombre: no se elige, se descarta.

    Un empate es una señal de que no se sabe, no una invitación a elegir. Descartar un
    candidato se ve en pantalla («no sé con qué símbolo cotiza»); analizar la empresa
    equivocada y enseñarlo como si fuera la de la noticia no se ve nunca.
    """
    indice = catalogo._construir([
        {"symbol": "AAA", "name": "Acme Corporation"},
        {"symbol": "BBB", "name": "Acme Corp"},
    ])
    assert "acme" not in indice


def test_el_catalogo_manda_sobre_el_alias(monkeypatch):
    """Dos casos REALES medidos el 29-12-2026, y el segundo es el peligroso.

    El alias busca por trozos. Sobre el nombre de un fondo eso resuelve al revés:
    «iShares Bitcoin Trust ETF» daba BTCUSDT, que es otro instrumento, y «Direxion Daily
    S&P 500 Bear 1X ETF» daba SPY, que es LO CONTRARIO del fondo. Con el segundo, el
    sistema diría «compra» mirando el índice y Axel compraría el fondo que gana cuando el
    índice baja.
    """
    monkeypatch.setattr(catalogo, "indice", lambda refrescar=False: {
        "ishares bitcoin trust etf shares": "IBIT",
        "direxion daily s&p 500 bear 1x etf": "SPDN",
    })
    assert explorador.resolver("iShares Bitcoin Trust ETF Shares", "", "accion")[0] == "IBIT"
    assert explorador.resolver("Direxion Daily S&P 500 Bear 1X ETF", "", "accion")[0] == "SPDN"


def test_un_fondo_que_no_esta_en_el_catalogo_se_descarta(monkeypatch):
    """Y si el catálogo no lo tiene, NO lo adivina el alias.

    Dentro del nombre de un ETF, «bitcoin» o «s&p 500» dicen qué SIGUE el fondo, no qué es.
    Adivinarlo es exactamente como se acaba analizando lo contrario, así que se descarta y
    se dice en pantalla.
    """
    monkeypatch.setattr(catalogo, "indice", lambda refrescar=False: {})
    for nombre in ("Algún Bitcoin Strategy ETF", "ProShares Short S&P 500",
                   "Direxion Daily Bitcoin Bear 2X Shares"):
        assert explorador.resolver(nombre, "", "accion")[0] == "", nombre


def test_el_bitcoin_pelado_se_sigue_resolviendo(monkeypatch):
    """Lo que el alias hacía bien se queda: «el bitcoin» en un grupo de trading es BTCUSDT."""
    monkeypatch.setattr(catalogo, "indice", lambda refrescar=False: {})
    assert explorador.resolver("el bitcoin", "", "cripto")[0] == "BTCUSDT"
    assert explorador.resolver("Ethereum", "", "cripto")[0] == "ETHUSDT"


def test_sin_catalogo_no_se_rompe(monkeypatch):
    """Si el bróker no contesta, se descarta el candidato; no se revienta la pantalla."""
    monkeypatch.setattr(catalogo, "indice", lambda refrescar=False: {})
    assert explorador.resolver("Una Empresa Rarísima", "", "accion")[0] == ""


def test_nunca_se_le_piden_a_alpaca_mas_de_100(monkeypatch):
    """Alpaca RECHAZA `top` mayor que 100 con un 400; no lo recorta.

    Esto estuvo roto en producción. `listar_activos` pedía `limite * 3`, así que con
    cualquier límite por encima de 33 la llamada moría, y el barrido de mercado pide 200:
    «Busca tú en acciones de EE. UU.» fallaba entero antes de mirar una sola vela. Lo
    encontré el 29-12-2026 midiendo otra cosa.
    """
    import markets.alpaca as alpaca
    pedidos = []

    def falso_get(base, path, params=None):
        if "most-actives" in path:
            pedidos.append((params or {}).get("top"))
            return {"most_actives": [{"symbol": "AAPL"}, {"symbol": "NVDA"}]}
        return {"AAPL": {"dailyBar": {"c": 1.0, "v": 10.0}},
                "NVDA": {"dailyBar": {"c": 2.0, "v": 10.0}}}

    monkeypatch.setattr(alpaca, "_get", falso_get)
    for limite in (20, 34, 100, 200, 1000):
        alpaca.AlpacaMarket().listar_activos(limite)
    assert pedidos, "no se llegó a pedir nada"
    assert all(p <= 100 for p in pedidos), f"se pidió por encima del tope de Alpaca: {pedidos}"
