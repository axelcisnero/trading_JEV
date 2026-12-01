# Jev Trader (MVP)

Asistente de decisión para Binance **spot**:

velas de Binance + indicadores → (LLM opcional ordena noticias y redes) → **Jev** responde preguntas tipadas → **reglas fijas en código** deciden y calculan el tamaño → pasos para poner la orden → **bitácora**.

Para usarla no hace falta saber programar: ver [GUIA.md](GUIA.md).

## Arrancar

Doble clic en **`Jev Trader.bat`**. La primera vez crea el entorno e instala las dependencias solo.

A mano, en PowerShell:

```powershell
cd C:\dev\trade
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # si da error de políticas: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
python check_jev.py                    # verifica la key y lista los modelos
streamlit run app.py
```

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

No tocan internet ni la API de Jev: todo va con respuestas simuladas. Tienen que pasar antes de
cada despliegue.

Se abre en http://localhost:8501

## API key de Jev

- Se lee de la **variable de entorno de usuario** `JEV_API_KEY`. Si la consola se abrió antes de crearla, se lee del registro del usuario (`HKCU\Environment`).
- No va en `.env` ni en ningún archivo. Nunca se imprime, y los errores la ocultan como `***`.
- Todo lo que llama a Jev se ejecuta en tu PC.

## Caché y versión del modelo

- Cada respuesta cruda se guarda en `jev_cache/<hash>.json`, con el request sin imagen y sin key. Un request idéntico reutiliza la caché. Se puede desactivar en *Ajustes avanzados*.
- Desarrollo: `JEV_MODEL=jev-latest`. Cuando sea estable, fíjalo en `.env` con `JEV_MODEL=jev-1.14.0` (es el modelo que `jev-latest` resuelve hoy). La caché distingue el modelo, porque forma parte del hash.

## Archivos

| Archivo | Qué hace |
|---|---|
| `Jev Trader.bat` | Lanzador de un clic: prepara el entorno si falta y abre la app |
| `GUIA.md` | Manual corto para usarla sin saber programar |
| `markets/` | Adaptadores por fuente. `base.py`: interfaz común y las 6 temporalidades. `binance.py`: velas y reglas del par desde la API pública |
| `indicators.py` | RSI, EMAs, ATR, MACD y el resumen numérico que viaja a Jev |
| `jev.py` | Arma las preguntas y llama a `POST /v1/systemone` (con la captura como asset si la subes) |
| `llm.py` | Opcional. Resume noticias y redes y lista preguntas que faltan |
| `decision.py` | Reglas + tamaño de posición por riesgo fijo + pasos para Binance |
| `journal.py` | Bitácora SQLite (`bitacora.db`) con win rate y PnL |
| `app.py` | Interfaz Streamlit: *Analizar*, *Mis operaciones*, *Ayuda* |
| `check_jev.py` | Prueba la key con `GET /v1/models` |
| `tests/` | pytest: reglas y montos, adaptadores, caché de Jev, secretos y la pantalla completa |

## Interfaz

Pensada para alguien que sabe de trading y no de código:

- La barra lateral pide solo **dinero** y **estilo** (Prudente / Normal / Atrevido). Los umbrales quedan fijados por el estilo y se pueden tocar en *Ajustes avanzados*.
- Un botón, **Analizar ahora**, hace todo: mercado, LLM opcional, Jev y reglas.
- El resultado es un veredicto grande, los precios y la cantidad, los pasos para Binance, qué regla falló y cómo lo ve Jev en porcentajes.
- Si cambias dinero o estilo, la decisión se recalcula sin volver a llamar a Jev.

## Preguntas a Jev

| Nombre | Tipo | Uso en las reglas |
|---|---|---|
| `direccion` | choice: long / short / no_operar | Debe ser long, con confianza y probabilidad mínimas |
| `fuerza_tendencia` | score 0–4 | ≥ 2,5 para comprar (estilo Normal) |
| `noticia_negativa` | noul | ≤ 0,4 |
| `sentimiento_favorable` | noul | Solo entra en el puntaje |
| `sobreextendido` | noul | ≤ 0,6 |
| `grafico_alcista` | noul (solo con captura) | ≥ 0,5 |

Para cambiar o añadir preguntas, edita `build_questions()` en `jev.py` y el árbitro en `decision.py`.

## Importante

- La **confianza** de Jev mide qué tan clara es su lectura de los datos. No es la probabilidad de ganar.
- En spot, con stops ajustados, el riesgo del 1 % suele pedir más capital del que tienes. Por eso la app limita la cantidad a tu capital y te avisa.
- Haz 30–50 operaciones en papel o con montos mínimos y revisa la bitácora antes de subir montos.
- Nunca subas `.env` a GitHub.
