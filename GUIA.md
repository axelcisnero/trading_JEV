# Guía rápida de Jev Trader

Para usar la app no hace falta saber programar. Esto es todo lo que necesitas.

## 1. Abrirla

Doble clic en **Jev Trader.bat**.

- La primera vez tarda un par de minutos: se prepara sola.
- Se abre una ventana negra (no la cierres mientras uses la app) y, detrás, el navegador en
  `http://localhost:8501`.
- Para cerrar todo: cierra la ventana negra.

Si el navegador no se abre solo, escribe `http://localhost:8501` en la barra de direcciones.

## 2. Lo primero: tu dinero

En la barra de la izquierda:

1. **¿Cuánto puedes poner en esta operación?** Pon solo el dinero que vas a usar, no todo lo que tienes
   en Binance.
2. **Tu estilo**: Prudente, Normal o Atrevido. Si dudas, Normal.

Debajo verás, en letra grande, cuánto pierdes como mucho si salta el stop. Ese número manda: si te
incomoda, baja el dinero o cambia a Prudente.

Los **ajustes avanzados** son para afinar umbrales. Si no sabes qué son, no los toques.

## 3. Analizar

1. Elige la **moneda** y la **temporalidad** (4 horas es un buen punto de partida).
2. Di cuánto aguantarías la operación: horas, días o semanas.
3. Si leíste noticias o viste movimiento en redes, ábrelo y **pégalo**. Puedes subir también una
   captura de tu gráfico. Es opcional, pero cuanto más contexto, mejor decide Jev.
4. Pulsa **Analizar ahora**.

## 4. Leer el resultado

| Veredicto | Qué hacer |
|---|---|
| ✅ **Señal de compra** | Tienes precio de entrada, stop, objetivo y cantidad exacta. Los pasos para Binance salen debajo. |
| 🟡 **Dudoso** | Casi todo encaja, pero Jev no lo ve claro. Míralo tú o espera a la siguiente vela. |
| 🔻 **Hacia abajo** | No compres. En spot no se gana cuando baja. |
| ⛔ **No operar** | Falta alguna condición. Quedarse fuera también es operar bien. |

Debajo siempre tienes dos cosas: **qué se cumplió y qué no** (las reglas, una por una) y **cómo lo ve
Jev** (sus probabilidades). Si algo sale en rojo, ahí está el motivo.

Si cambias el dinero o el estilo en la barra lateral, los números se recalculan al momento sin volver
a preguntarle a Jev.

## 5. Poner la orden

**La app no opera por ti.** Te da los números y tú los escribes en Binance, siguiendo los pasos que
aparecen en pantalla: primero una orden límite de compra, y cuando se llene, una OCO de venta con el
objetivo y el stop.

Dos reglas que no conviene romper:

- Nunca muevas el stop hacia abajo.
- Nunca pongas más dinero del que te dijo la app, aunque "se vea clarísimo".

## 6. Apuntar cómo terminó

Cada análisis se guarda solo en la pestaña **Mis operaciones**, lo operes o no. Cuando una operación
termine, vuelve ahí, elige su número y apunta si fue ganada, perdida o si ni siquiera entraste.

Esto es lo que después dice si el sistema te sirve o no. Con unas 30 operaciones apuntadas ya se ve.
Hasta entonces, montos mínimos.

## Si algo va mal

| Lo que ves | Qué pasa |
|---|---|
| «Falta la clave de Jev» | La clave no está puesta en esta computadora. En la pestaña **Ayuda** de la app está el comando para dejarla puesta. |
| «No pude leer el mercado» | O no hay internet, o el par no existe. Se escribe junto y en mayúsculas: `BTCUSDT`. |
| «Capital insuficiente para el mínimo de Binance» | Con ese dinero y ese stop no se llega al mínimo de 5 USDT. Sube el dinero o usa una temporalidad mayor. |
| La ventana negra se cierra sola | Falta Python. Instálalo desde python.org marcando «Add python.exe to PATH» y vuelve a dar doble clic. |

## Lo que nunca hace la app

- No pone órdenes ni toca tu cuenta de Binance.
- No necesita tus claves de Binance para analizar: lee precios públicos.
- No guarda ninguna clave en archivos del proyecto.
