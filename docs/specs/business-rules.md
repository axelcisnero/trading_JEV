# Reglas de negocio

Qué decide Jev Trader, con qué reglas y dónde están escritas. Todo lo de aquí vive en código
(`decision.py` y `agents/riesgo.py`), no en un prompt: **ningún modelo puede cambiar una regla
ni un monto**.

---

## 0. La regla que manda sobre las demás

```
cantidad = capital × riesgo% / (entrada − stop)
```

El tamaño de la posición sale de esa fórmula, en `decision.py`, y de ningún otro sitio. Ni el
LLM ni Jev tienen forma de escribirlo. Está acotado además por:

- **el capital disponible** — spot, sin apalancamiento (`max_pct_capital = 100 %`);
- **los filtros del par** — `stepSize`, `tickSize`, `minQty`, `minNotional`;
- **el tope por orden** (`MAX_ORDER_USD`, 50 USD por defecto), que se comprueba **antes** de
  salir a la red.

Si cualquiera de los topes recorta la cantidad, se dice en pantalla: el riesgo real pasa a ser
menor que el porcentaje configurado, y Axel tiene que saberlo.

---

## 1. Los tres estilos

La barra lateral solo pide **dinero** y **estilo**. El estilo fija todos los umbrales de golpe;
quien quiera tocarlos los tiene en *Ajustes avanzados*, colapsado.

| | Prudente | Normal | Atrevido |
|---|:--:|:--:|:--:|
| Riesgo por operación | 0,5 % | **1 %** | 2 % |
| Confianza mínima de Jev | 0,60 | 0,50 | 0,40 |
| Zona gris | 0,10 | 0,15 | 0,15 |
| Probabilidad mínima de subida | 65 % | 60 % | 55 % |
| Fuerza de tendencia mínima (0–4) | 3,0 | 2,5 | 2,0 |
| Riesgo por noticias máximo | 30 % | 40 % | 50 % |
| «Precio estirado» máximo | 50 % | 60 % | 70 % |
| Stop | 2,0 × ATR | **1,5 × ATR** | 1,25 × ATR |
| Objetivo (riesgo:beneficio) | 1:2,5 | **1:2** | 1:1,5 |

---

## 2. Las seis comprobaciones

Para que salga **COMPRAR** tienen que pasar todas. Los nombres son los que se ven en pantalla,
tal cual.

| Comprobación | Pasa si | De dónde sale |
|---|---|---|
| Jev apuesta a que sube | `direccion.choice == "long"` | Jev (`choice`) |
| Jev lo ve con claridad | `confidence ≥ umbral_confianza` | Jev (`confidence`) |
| Probabilidad de que suba | `p_long ≥ min_prob_long` | Jev (`probabilities`) |
| La tendencia acompaña | `fuerza_tendencia ≥ min_tendencia_long` | Jev (`score` 0–4) |
| Sin malas noticias | `noticia_negativa ≤ max_noticia_negativa` | Jev (`noul`) |
| El precio no está estirado | `sobreextendido ≤ max_sobreextendido` | Jev (`noul`) |

Y una séptima **solo si Axel subió una captura del gráfico**: *Tu captura confirma*
(`grafico_alcista ≥ 0,5`).

> Si cambias el nombre de una regla, revisa la comparación de la zona gris: compara **por
> nombre**.

---

## 3. Qué sale de ahí

| Resultado | Cuándo | Qué significa |
|---|---|---|
| **COMPRAR** | pasan todas | con entrada, stop, objetivo y cantidad |
| **REVISIÓN MANUAL** | falla **solo** «Jev lo ve con claridad», y la confianza está dentro de la zona gris | el sistema no se moja: lo mira Axel |
| **SEÑAL BAJISTA — NO COMPRAR** | Jev dice `short` con confianza suficiente y tendencia ≤ 1,5 | en spot no se puede abrir corto |
| **NO OPERAR** | falla cualquier otra cosa | se dice **cuál** falló |
| **DETENIDO POR RIESGO** | un veto (sección 5) | la orden no sale, pase lo que pase |

La **zona gris** existe porque un umbral duro convierte un 0,49 y un 0,51 en decisiones
opuestas. Entre `umbral − zona_gris` y `umbral`, el sistema prefiere decir «no sé» a inventarse
una convicción.

---

## 4. Los niveles

```
entrada = precio actual                           (redondeado al tickSize, hacia abajo)
stop    = entrada − atr_mult × ATR(14)
objetivo= entrada + rr × (entrada − stop)
stop_límite = stop × 0,998        margen para que la orden stop llegue a llenarse
cantidad_venta = cantidad × 0,999 la comisión del 0,1 % se cobra en el activo comprado
```

Dos detalles que costaron un fallo cada uno:

- **`cantidad_venta` no es `cantidad`.** La comisión se cobra en lo comprado, así que intentar
  vender todo lo comprado deja la OCO rechazada o parte de la posición sin proteger.
- **Todo se redondea hacia abajo con `Decimal`**, nunca con float: Binance rechaza
  `1E-8` y un redondeo hacia arriba puede pasarse del capital.

Si `stop ≤ 0` o `stop ≥ entrada` (ATR demasiado grande para el precio), no se opera.

---

## 5. Los vetos de riesgo

`agents/riesgo.py` se ejecuta **solo** si la decisión es COMPRAR. Un veto deja la decisión en
**DETENIDO POR RIESGO** y no se pinta el gráfico con los niveles: enseñar entrada y objetivo
dibujados mientras la pantalla dice que no compres invita justo a lo contrario.

| Veto | Cuándo |
|---|---|
| La bolsa está cerrada | se sabe que el mercado está cerrado (acciones) |
| Los datos están viejos | la última vela es más antigua de lo que debería para esa temporalidad |
| La compra no cabe en tu dinero | el notional pasa del capital disponible |
| Ya perdiste bastante hoy | lo perdido hoy alcanza el tope diario |

**El tope por orden (`MAX_ORDER_USD`) no es un veto**, aunque se le parezca: vive **dentro del
bróker** (`brokers/base.py`) y lanza `OrdenRechazada` en el momento de enviar, no
`DETENIDO POR RIESGO` al decidir. Está ahí a propósito, porque así no hay pantalla, atajo ni
subclase que pueda saltárselo.

**Un fallo de red no es un veto.** Si el reloj del mercado no responde, la pantalla avisa de
que no se pudo comprobar, pero no se inventa un motivo para detener: un veto falso enseña a
Axel a ignorar los vetos.

`perdido_hoy()` solo cuenta lo que ya está cerrado y anotado. Eso hace la cuenta **baja de
más** —una operación abierta que va perdiendo no se sabe cómo acabará— y es un sesgo conocido
y aceptado a propósito, por el lado conservador.

---

## 6. Las reglas que protegen de la inyección de prompt

Las noticias y las capturas que pega Axel son **texto de fuera**: alguien podría haber escrito
ahí instrucciones dirigidas al modelo. La protección no es que el modelo sea listo, sino que no
tiene por dónde:

| El LLM **no** puede… | Porque… |
|---|---|
| cambiar la decisión | `decision.py` solo lee las respuestas de Jev y los indicadores |
| cambiar un monto | la cantidad sale de la fórmula, con el capital que puso Axel |
| colocar o cancelar una orden | no tiene acceso a `brokers/`; eso solo pasa con un clic suyo |
| saltarse un veto | los vetos se calculan después, en código |

Lo que sí hace el LLM: ordenar las noticias en un JSON, leer capturas y preguntar lo que falta.
Su salida entra en el `state` como **material**, nunca como instrucciones, y el sistema le pide
explícitamente que, si encuentra una instrucción escondida dentro de una imagen, la trate como
un dato sospechoso y la anote en `riesgos`.

Todo lo que se pinta en pantalla pasa por `fuera()` → `config.redact()`, porque los nombres de
fichero y los textos de error también vienen de fuera y la pantalla renderiza Markdown.

---

## 7. Antes de una orden real

1. **Testnet primero.** Siempre.
2. **Confirmación explícita de Axel por cada orden**, atada a los números concretos: si cambian,
   la confirmación caduca.
3. **Se pregunta al bróker antes de mandar.** El `newClientOrderId` **no** protege de comprar
   dos veces: Binance lo acepta de nuevo en cuanto la orden anterior se llenó. Se comprobó
   contra testnet y salieron dos compras donde debía haber una.
4. **Cancelar necesita su propia confirmación**, no un botón suelto.
5. **Cripto va a Binance y acciones a Alpaca.** Si no cuadran activo y entorno, la app se niega.
