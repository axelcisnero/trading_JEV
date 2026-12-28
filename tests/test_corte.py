"""Velas cortadas en una fecha: la pieza que impide mirar el futuro.

Todo lo de aquí protege una sola cosa. Al reproducir un día pasado, el sistema solo puede
ver lo que ya había cerrado entonces. Si se cuela una vela posterior, el resultado no sale
malo: sale **bueno y falso**, y eso anima a operar con dinero de verdad.
"""
from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd
import pytest

import markets
from markets.base import recortar_hasta


def _velas(horas, inicio="2026-12-16 00:00", cada="4h"):
    idx = pd.date_range(inicio, periods=horas, freq=cada)
    return pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
                         "volume": 10.0}, index=idx)


# ------------------------------------------------- la regla, que es una sola

def test_la_vela_a_medio_formar_se_tira():
    """La de las 08:00 cierra a las 12:00: a las 09:00 todavía no sabe cómo acaba.

    Una vela OHLC no guarda el orden de lo que pasó dentro, así que quedársela sería
    contarle al sistema el máximo y el mínimo de horas que aún no han ocurrido.
    """
    df = recortar_hasta(_velas(5), pd.Timestamp("2026-12-16 09:00"), "4h")
    assert list(df.index.strftime("%H:%M")) == ["00:00", "04:00"]


def test_la_que_cierra_justo_en_el_corte_se_queda():
    """Cerrada es cerrada. Tirarla sería perder información que sí existía."""
    df = recortar_hasta(_velas(5), pd.Timestamp("2026-12-16 08:00"), "4h")
    assert list(df.index.strftime("%H:%M")) == ["00:00", "04:00"]


def test_sin_fecha_de_corte_no_se_toca_nada():
    original = _velas(5)
    assert recortar_hasta(original, None, "4h") is original


def test_un_corte_anterior_a_todo_deja_la_tabla_vacia():
    """Vacío es la respuesta correcta, y quien llame tiene que notarlo, no recibir velas."""
    assert len(recortar_hasta(_velas(5), pd.Timestamp("2020-01-01"), "4h")) == 0


@pytest.mark.parametrize("corte", [
    datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc),      # con zona
    datetime(2026, 12, 16, 9, 0),                           # sin zona
    pd.Timestamp("2026-12-16 09:00"),
    "2026-12-16 09:00",
])
def test_da_igual_como_venga_la_fecha(corte):
    assert len(recortar_hasta(_velas(5), corte, "4h")) == 2


def test_los_meses_no_duran_todos_lo_mismo():
    """43.200 minutos son 30 días. Enero tiene 31.

    Sumar minutos a ojo daría por cerrada el 31 de enero una vela que cierra el 1 de
    febrero, y esa vela todavía se estaba formando. Equivocarse por un día aquí es
    exactamente el fallo que este archivo existe para impedir.
    """
    meses = pd.DataFrame({"close": [1.0, 2.0]},
                         index=pd.to_datetime(["2026-01-01", "2026-02-01"]))
    assert len(recortar_hasta(meses, pd.Timestamp("2026-01-31"), "1M")) == 0
    assert len(recortar_hasta(meses, pd.Timestamp("2026-02-01"), "1M")) == 1


# ------------------------------------------------- que las fuentes lo usen de verdad

def test_binance_pide_el_corte_y_ademas_recorta():
    """Fiarse solo de `endTime` no basta: incluye la vela que contiene ese instante.

    O sea que la API devuelve la vela a medio formar aunque se le pida el corte. Si el
    recorte de después desapareciera, el futuro entraría por la puerta de atrás sin que
    nada se quejara, y por eso esta prueba comprueba las DOS cosas.
    """
    crudas = [[int(pd.Timestamp(t).timestamp() * 1000), "1", "2", "0.5", "1.5", "10",
               0, 0, 0, 0, 0, 0]
              for t in ("2026-12-16 00:00", "2026-12-16 04:00", "2026-12-16 08:00")]
    with patch("markets.binance._get", return_value=crudas) as falso:
        df = markets.fuente("binance").get_candles(
            "BTCUSDT", "4h", 50, hasta=datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc))
    assert "endTime" in falso.call_args[0][1], "no se le pidió el corte a Binance"
    assert len(df) == 2, "llegó la vela a medio formar y no se recortó"


def test_alpaca_cuenta_hacia_atras_desde_el_corte_no_desde_hoy():
    """Contar desde hoy para reproducir un día de hace dos semanas pediría una ventana que
    empieza demasiado tarde: devolvería muchas menos velas, y sin avisar."""
    from markets.alpaca import _desde
    con = _desde("1d", 300, datetime(2026, 12, 16, tzinfo=timezone.utc))
    sin = _desde("1d", 300)
    assert con < sin, "la ventana con corte tiene que empezar antes que la de hoy"
    assert con.startswith("202"), con


def test_la_interfaz_obliga_a_las_dos_fuentes():
    """Si una fuente nueva olvida `hasta`, el reproductor miraría el futuro con ella."""
    import inspect
    for nombre, clase in markets.FUENTES.items():
        firma = inspect.signature(clase.get_candles)
        assert "hasta" in firma.parameters, f"{nombre} no acepta fecha de corte"
