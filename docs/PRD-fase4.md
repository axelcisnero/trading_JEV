# Jev Trader: PRD de la fase 4

> Escrito el 24-12-2026, después de presentar el Proyecto Final y de usar el sistema con
> noticias reales. La fase 3 está en [`PRD-fase3.md`](PRD-fase3.md) y la arquitectura real en
> [`specs/architecture.md`](specs/architecture.md).

## 1. Qué cambió desde la fase 3

El 16-12 Axel le dio al sistema 35 capturas de WhatsApp y un texto. Analizó 16 activos y dijo
**NO OPERAR en los dieciséis**. Al día siguiente, los siete de cripto se resolvieron: los siete
habrían saltado por el stop.

El sistema acertó. Y aun así, como producto falló, porque **una lista de dieciséis rechazos no
es una asesoría**. Esta fase va de eso.

## 2. Objetivo

Dos cosas, y la segunda es nueva:

1. Que el sistema **produzca consejo accionable casi todos los días**, sin relajar ni un umbral.
2. Que **aguante las preguntas de alguien que sabe operar**. Axel quiere enseñarlo a gente del
   oficio y buscar inversionistas, y esa audiencia pregunta cosas que el profesor no preguntó.

## 3. El diagnóstico: el problema es el embudo, no el filtro

Hoy el sistema mira 14 activos del catálogo más lo que saque de las noticias, con un tope de 24.
Un filtro estricto sobre 14 candidatos da cero casi siempre. El mismo filtro sobre 200 da unos
cuantos.

**La exigencia no se toca. Lo que se ensancha es la entrada.** Bajar umbrales produciría más
señales de compra al instante, y ninguna sería mejor que las de ahora: serían las mismas que el
sistema rechazaba hace un minuto.

## 4. Fuera de alcance, y por qué

Cuatro cosas que se han pedido y que **no** se van a hacer. Están aquí para que nadie las
reabra sin leer el motivo.

### 4.1 Vender en corto

En spot no se puede: habría que pedir prestado el activo, y eso es una cuenta de margen. El
problema de fondo no es el apalancamiento sino que **la pérdida deja de tener techo**. Una
acción solo puede caer un 100 %, pero subir puede subir mil.

Eso rompe la promesa central del sistema. La fórmula `capital × riesgo% / (entrada − stop)`
promete que si salta el stop pierdes el 1 %. Comprando, lo peor acotado es perder lo que
pusiste. Vendiendo en corto, un hueco de apertura te saca muy por encima del stop y la promesa
es falsa.

**La alternativa que sí entra:** ETF inversos (`SH`, `PSQ`), comprobados contra Alpaca el
24-12. Suben cuando el índice baja y **se compran**, así que conservan todas las protecciones.

### 4.2 Predicciones certeras

No existen. Y no hacen falta: con el objetivo al doble del riesgo, el sistema **gana dinero
acertando el 40 %**, y el punto de equilibrio está en el 33 %.

Lo que debe ser exacto es el tamaño de la apuesta y dónde se sale, no el pronóstico.

### 4.3 Ajuste automático de umbrales con los datos de hoy

Hay **7 operaciones resueltas**, todas del mismo mercado y del mismo día. Con siete datos y diez
umbrales se puede «aprender» cualquier cosa: el sistema quedaría mejor explicando el pasado y
peor prediciendo el futuro, que es el fracaso que no se ve venir hasta que cuesta dinero.

La calibración entra en E6, y solo con la muestra que se genere en E2.

### 4.4 Manejar dinero de terceros

Buscar inversionistas para construir la herramienta es una cosa. Operar la cuenta de otra
persona es otra, y tiene implicaciones legales en Panamá que este documento no resuelve. El
sistema aconseja a quien lo usa, sobre su propio dinero.

## 5. Lo que ya existe y no hay que rehacer

| Pieza | Estado |
|---|---|
| Leer noticias pegadas y repartirlas por activo | Hecho (`explorador.py`) |
| Aconsejar en qué invertir, ordenado | Hecho, es «Qué mirar» |
| Stop loss, take profit y cuánto invertir | Hecho (`decision.py`) |
| Leer velas e indicadores | Hecho (`markets/`, `indicators.py`) |
| Interfaz para quien no sabe de trading | Hecho, es el principio de diseño de la app |
| Bitácora y veredicto automático | Hecho (`journal.py`, `evaluator.py`) |
| Acierto por confianza de Jev, contra la línea del azar | Hecho (`dashboard.py`) |

**Cinco de las ocho cosas que pide la idea ya funcionan.** Esta fase completa las otras tres.

## 6. Etapas, en orden

### E1. Embudo de dos etapas

Cribar cientos de activos sin gastar una llamada por cada uno.

- **Etapa barata:** `indicators.py` es código puro, sin API. Tendencia, RSI y ATR sobre 200
  activos cuesta solo pedir velas.
- **Etapa cara:** a Jev van únicamente los finalistas, unos veinte.

Esto es lo que convierte «ninguno» en «estos tres», y además **es lo que hace viable E2**.

Criterios de aceptación:
- [ ] Se criban 200 activos sin pasar de ~25 llamadas a Jev por tanda.
- [ ] El criterio de la criba está en código, es determinista y tiene pruebas.
- [ ] Los umbrales de la decisión **no cambian**: lo que se ensancha es la entrada.

### E2. Backtest histórico

**Es la etapa que más importa para el objetivo nuevo.** Quien sabe operar va a preguntar «¿en
cuántas operaciones has probado esto?», y hoy la respuesta es siete.

Todas las piezas existen: `markets/` da velas históricas, `decision.py` es determinista y
`evaluator.py` ya sabe juzgar un resultado contra las velas siguientes.

Dos trampas que hay que evitar, y que invalidan un backtest si se cuelan:
- **Mirar el futuro.** Los indicadores de una decisión del 3 de marzo solo pueden usar velas
  hasta el 3 de marzo. Hoy `markets/` devuelve las últimas N velas; hace falta pedirlas a una
  fecha de corte.
- **Confundir lo que se mide.** Sin noticias históricas, el backtest mide **las reglas de
  precio**, no la ruta con noticias. Eso se dice en el resultado, no se esconde.

Criterios de aceptación:
- [ ] Miles de decisiones sobre varios años y varios activos.
- [ ] Cada resultado se compara con la **línea base del azar** del mismo activo, como ya hace
      `evaluator.linea_base()`. Un número suelto no significa nada.
- [ ] El informe dice qué mide y qué no mide.
- [ ] Ninguna decisión usa un dato posterior a su propia fecha, y hay una prueba que lo fija.

### E3. ETF inversos

Añadir `SH` y `PSQ` al catálogo, para que un mercado a la baja también produzca consejo.

- [ ] Se compran como cualquier otro activo, sin código especial.
- [ ] La pantalla explica qué son, porque «compro esto y gano si baja» no es obvio.
- [ ] **El `SQQQ` y los apalancados quedan fuera**, con el motivo escrito.

### E4. Noticias automáticas

Que el sistema busque las noticias en vez de esperar capturas.

Primera fuente: la API de noticias de Alpaca, **comprobada el 24-12 con las claves que ya
existen**. Cada noticia viene con su ticker ya puesto por el proveedor, lo que elimina una clase
entera de errores: hoy el modelo adivina de qué empresa habla cada texto.

- [ ] Un paquete `noticias/` con una clase por fuente, igual que `markets/`.
- [ ] No toca `decision.py`: solo produce el texto que `explorador.explorar()` ya recibe.
- [ ] Las noticias privadas de Axel siguen sin entrar a Git.

### E5. Guardar las exploraciones

Hoy una tanda de «Qué mirar» muere al recargar la página. Es el issue
[#59](https://github.com/axelcisnero/trading_JEV/issues/59), encontrado usando el sistema de
verdad.

- [ ] Sobrevive a recargar y a reiniciar el contenedor.
- [ ] **No entra en `decisiones`**: una exploración no es una decisión, y meterla falsearía el
      win rate con quince rechazos por tanda que nadie se planteó operar.

### E6. Calibración, al final

Solo cuando E2 haya generado muestra de verdad.

- [ ] Por debajo de un mínimo de operaciones por grupo, **no se ajusta nada** y se dice por qué.
- [ ] Lo que se ajusta son umbrales, no «la predicción».
- [ ] Lo aprendido se valida contra un tramo que no se usó para aprender.
- [ ] El tablero sigue sin enseñar un número que no sabe.

## 7. Lo que preguntará quien sabe operar

Escrito aquí para que no pille por sorpresa.

| Pregunta | Respuesta hoy |
|---|---|
| ¿Cuál es tu ventaja? | Ninguna demostrada. 7 observaciones |
| ¿Contra qué la mides? | Contra el azar en el mismo activo: 83,6 % |
| ¿Backtest? | **No hay.** Es E2 |
| ¿Solo largos? | Sí, y por qué está en 4.1 |
| ¿Qué pasa si el modelo se equivoca? | El monto y el stop no los calcula ningún modelo |

La respuesta honesta a la primera es la que da credibilidad con esa audiencia: **el sistema
todavía no demuestra ventaja, y está construido para no fingir que la tiene.** El tablero
enseña «—» cuando no sabe, y compara siempre contra el azar.

El argumento de venta no es que acierte. Es que **convierte la disciplina en algo mecánico**:
calcula cuánto arriesgar, pone el stop antes de entrar y se niega a operar cuando no se cumplen
las condiciones. Eso es lo que una IA de chat no hace.
