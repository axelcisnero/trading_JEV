# AI Development Log

Registro de cómo se construyó Jev Trader con un equipo de agentes. Una entrada por tarea, la más
reciente arriba. Formato y reglas: [`.claude/skills/registrar-en-ai-log/SKILL.md`](../../.claude/skills/registrar-en-ai-log/SKILL.md).

**Director del proyecto:** Axel Cisnero. Los agentes proponen y ejecutan; **las decisiones y el
merge son suyos.**

**Agentes de desarrollo** (definidos en [`.claude/agents/`](../../.claude/agents/)): Planificador,
Arquitecto, Implementador, Tester, Revisor y DevOps.

> La columna "Qué se corrigió" es la importante: si siempre dijera "nada", no se estaría contando la
> verdad.

---

### 2026-12-15 · Evaluar demasiado pronto condenaba la decisión (#49, PR #50)

**Agentes.** Implementador. Modelo: Opus 5.

**Lo destapó un destrozo mío.** Axel pidió sembrar la bitácora del VPS para que «¿Funciona?»
tuviera datos en la presentación. Corrí siete análisis reales de cripto y, acto seguido,
`evaluar_pendientes()`. Como acababan de tomarse no había velas posteriores, y las siete
quedaron anotadas «sin datos».

Ahí estaba el fallo: esa anotación es **definitiva**. `para_evaluar()` salta toda fila con
`auto_estado` fuera de los estados vivos, y solo `sin resolver` lo era. Las siete no se
habrían vuelto a mirar jamás, ni cuando ya hubiera con qué juzgarlas.

**Y no hacía falta mi script para provocarlo.** El tablero llama al evaluador en cada carga,
así que bastaba con que Axel abriera «¿Funciona?» justo después de analizar algo. El uso
normal de la app destruía sus propios datos de medición, que es exactamente lo que esa
pestaña existe para no hacer.

**La causa es una palabra que significaba dos cosas.** `SIN_DATOS` cubría «todavía no ha
pasado nada» —temporal, se arregla esperando— y «no se puede saber» —no guardé el precio de
entonces, o la decisión es tan vieja que las velas ya no caben—. Lo primero ahora es
`AUN_PRONTO`, con estado propio, y se reintenta. Lo segundo sigue siendo definitivo, para no
pagar una llamada al mercado en cada carga del tablero por algo que no va a cambiar.

**Lo que NO se hizo, y es lo importante.** La tentación era rellenar la bitácora con
decisiones fechadas hacia atrás, para que mañana el tablero enseñe un win rate. Sería
inventar un historial que nunca ocurrió, y el proyecto tiene escrito que «un evaluador
optimista es peor que ninguno, porque Axel va a decidir con esos números si opera con dinero
de verdad». Las siete decisiones son de ahora mismo, con velas de Binance de ahora mismo, y
hasta que pasen sus doce horas el win rate seguirá diciendo «—».

`AUN_PRONTO` se dejó fuera de `RESUELTOS` a propósito y hay una prueba que lo fija: si colara
ahí, el tablero contaría como acierto algo que todavía no ha pasado.

785 pruebas en verde, cuatro nuevas, dos mutaciones comprobadas.

**Decisión de Axel.** Sembrar la bitácora para la presentación. El arreglo salió de ahí.

---

### 2026-12-15 · El botón no llevaba, y la noticia se quedaba atrás (#47, PR #48)

**Agentes.** Implementador. Modelo: Opus 5.

**Lo encontró Axel usándolo**, no una prueba:

> Le doy analizar net pero no hace nada, debe hacer algo?

Hacía algo: dejaba NET elegido en la otra pestaña. Pero un botón grande que al pulsarlo no
enseña nada es un botón roto, por mucho que por dentro funcione. Y en la misma tanda olió la
segunda, que era la grave:

> me sale pega aqui lo que has leido o arrastra una captura, en teoria ya eso se hizo en el
> paso anterior

**La noticia no viajaba.** «Qué mirar» analizaba el activo CON lo que decía la noticia y decía
COMPRAR; «Analizar» lo analizaba SIN ella. Dos veredictos distintos del mismo activo en el
mismo minuto. Y como las noticias solo pueden FRENAR una compra, nunca aprobarla, perderlas
por el camino aflojaba la decisión **siempre hacia el mismo lado**: el peligroso.

**Lo que se descartó en el intento anterior, revisado.** El 14-12 no se cambió de pestaña por
código porque `st.tabs` con `key` y `on_change="rerun"` vuelve las pestañas perezosas y se
supuso que eso rompería las pruebas que buscan `at.button[0]`. Se midió en vez de suponer:
**cero fallos de 65**. La suposición era cara y falsa, y el que la pagó fue Axel pulsando un
botón que no hacía nada.

**La tercera, de la misma raíz.** La explicación decía «No hay texto de contexto de noticias»
justo encima de un «riesgo por noticias 6%» calculado con esa noticia. `chat.explicar()` solo
miraba el contexto que prepara el chat, y la noticia heredada va cruda a Jev. Decir en
pantalla algo que no es cierto es peor que no explicar nada.

**Nada de esto es estado oculto.** La noticia heredada se enseña entera debajo del chat, y lo
que Axel escriba manda sobre ella. Cambiar de activo la tira: una noticia pegada al activo
equivocado es peor que no tener ninguna.

**Un límite de la herramienta, no de la app.** `AppTest` revienta con `options.index(valor)`
cuando el símbolo no está en el catálogo, aunque el `selectbox` de verdad lo acepta. Las
pruebas usan un símbolo del catálogo y el caso de fuera se comprobó a mano en el navegador,
de punta a punta: NET, señal de compra, entrada 344,96, stop 329,46, objetivo 375,96.

**Y de paso, lo que llevaba desde noviembre sin probarse.** La ruta con captura de gráfico
nunca se había ejercitado contra la API real: de 68 respuestas de Jev en caché, **cero**
llevaban imagen. Se probó: Jev devuelve `grafico_alcista`, aparece la séptima regla «Tu
captura confirma» y la decisión se calcula con ella, en 1,3 s. La prueba dejó a la vista un
hueco que queda apuntado: **nada comprueba que la captura sea del activo que se analiza**, así
que una captura de otra empresa entra sin quejarse.

782 pruebas en verde, seis nuevas, tres mutaciones comprobadas.

**Decisión de Axel.** Que el botón lleve de verdad, y que lo que pega una vez no haya que
pegarlo otra.

---

### 2026-12-15 · Todas las noticias del día de una vez (#45, PR #46)

**Agentes.** Implementador. Modelo: Opus 5.

**Axel me corrigió, y tenía razón.** Le dije que con 37 archivos cargara 25, analizara, y
volviera a cargar. Su respuesta:

> no me puedes decir que cargue de a 6 tandas porque esto no es fiable si quiero presentar el
> programa a un inversor (...) el querrá poner todas las noticias y que el programa le analice
> y le diga si vale la pena comprar, donde vale la pena comprar, cuanto invertir.

Lo que yo había dado eran muletas. **El tope de 25 es de UNA llamada a OpenRouter, no del
problema**, y partirlo por dentro era exactamente lo que había que hacer con él. Lo mismo con
el deslizador de «¿cuántos activos analizo?»: un tope que el usuario tiene que entender para
que el programa funcione bien es una fuga de la implementación hacia la pantalla.

**Qué se hizo.** `trocear()` reparte las capturas en grupos que caben en una llamada, por
número Y por peso. Las llamadas corren a la vez (cuatro como mucho). Lo que sale se junta y se
deduplica DESPUÉS de resolver el símbolo, porque una tanda dice «Nvidia» y otra «NVDA». Los
análisis también van en paralelo. Fuera el deslizador; queda un freno interno de 24, que es un
freno y no una pregunta.

**Qué se corrigió durante el trabajo.** Cuatro decisiones que no eran obvias:

1. **Los resultados vuelven en orden de ENTRADA, no de llegada.** El orden de llegada depende
   de qué servidor contestó antes, así que la misma tanda de noticias saldría ordenada distinta
   cada vez que se pulsa. Eso no se ve como un fallo: se ve como que el programa cambió de
   opinión.
2. **Una tanda que falla no tumba a las demás**, y se dice cuál falló y de cuántas. Callarlo
   sería lo peor posible: el análisis saldría igual de confiado con un tercio menos de material
   y en la pantalla no se notaría nada. Si fallan todas, se dice que no se pudo leer.
3. **El texto va solo con la primera tanda.** Repetirlo costaría cinco veces lo mismo y sacaría
   el mismo activo nombrado cinco veces desde el mismo párrafo.
4. **La caché de Jev se escribe aparte y se renombra.** El renombrado es atómico. Desde que se
   analizan varios activos a la vez hay varios hilos escribiendo en esa carpeta, y un archivo
   leído a medio escribir habría sido un fallo imposible de reproducir.

**Un resumen, no cinco.** Pegar los resúmenes de cinco tandas se lee como cinco trozos, y el
resumen es lo primero que se ve. Se juntan con una llamada de texto. Si falla, se pegan y se
avisa: el resumen no entra en ninguna decisión, así que no vale tumbar por él un análisis que
ya costó cinco llamadas. La primera versión escribía «los seis resúmenes coinciden en que…»;
se le dijo al prompt que escribiera como si hubiera leído todo de una vez, porque quien lo lee
no tiene por qué enterarse de cómo está hecho por dentro.

**Medido con el material real, no con un caso inventado.** Las 38 del martes de Axel: 36
capturas (6,6 MB) y 2 Word, cinco tandas, **35,9 segundos** de punta a punta —28 leyendo, 7
analizando—, 16 activos encontrados y 14 analizados. Antes de esto, 11 capturas no se habrían
mirado siquiera.

**La prueba que faltaba.** Las de la pantalla le ponían un doble a `explorar`, y un doble
acepta cualquier argumento: el día que la pantalla y el motor dejaran de encajar seguirían en
verde. Ahora hay una que corre el motor entero desde la pantalla y solo finge la red.
Comprobada por mutación: cambiarle el nombre a un argumento la pone roja y a la vieja no.
777 pruebas en verde, siete mutaciones comprobadas.

**Lo que NO se arregló, y se dice.** En la tanda real, el asistente le puso el símbolo `P` a
una empresa que no es esa, y `_PARECE_TICKER` lo aceptó porque es una letra mayúscula válida.
Salió NO OPERAR, pero un símbolo equivocado enseña las velas de otra empresa. Es anterior a
este cambio y queda apuntado.

**Decisión de Axel.** Que el programa aguante todo el material de un día sin que el usuario
tenga que saber cómo está hecho por dentro.

---

### 2026-12-14 · El veredicto ahora lleva al activo (#44, PR #43)

**Agentes.** Implementador. Modelo: Opus 5.

**De dónde salió.** No de leer el código: de recorrer el sistema entero en el navegador para
escribir el paso a paso (#43), con las noticias reales del lunes. Hacer de usuario enseñó dos
cosas que leer no enseña.

**Lo que estorbaba.** La pantalla decía «hoy miraría MRVL» y a continuación «ve a la pestaña
Analizar, elígelo». Elegirlo eran tres pasos a mano —cambiar de pestaña, cambiar de mercado a
acciones y escribir el símbolo— y «Analizar» abría siempre en Bitcoin. El sistema te decía qué
mirar y después te dejaba buscarlo. En una demo de cuatro minutos es justo el momento en el que
hay que acordarse de algo de memoria.

**Lo que se tiraba.** La columna se titulaba «Qué dice la noticia» y mostraba «Marvell
Technology». La frase que el asistente sí había extraído —«BofA mejoró su calificación de
Neutral a Compra»— estaba calculada en `Candidato.por_que` y no se enseñaba en ninguna parte.
Prometer una cosa y enseñar otra es peor que no poner la columna.

**Qué se corrigió.** Tres cosas durante el trabajo:

1. **El botón no podía limitarse a escribir el símbolo.** El selector de «Analizar» guarda la
   etiqueta que se ve («Nvidia (NVDA)»), no el símbolo. Meter «NVDA» a pelo dejaba dos entradas
   para el mismo activo, una con pinta de escrita a mano. Se añadió `etiqueta_de()`, que usa la
   del catálogo cuando existe.
2. **Se descartó cambiar de pestaña por código.** `st.tabs` lo permite con `key` y
   `on_change="rerun"`, pero eso vuelve las pestañas perezosas: solo corre la seleccionada, y
   las pruebas que buscan `at.button[0]` dejarían de encontrar nada. A dos días de la entrega no
   se cambia el modelo de ejecución de toda la pantalla por ahorrar un clic.
3. **Se comprobó antes de prometer.** La duda era si el estado de un widget se puede escribir
   desde otra pestaña. Sí se puede, si se hace en el callback del botón, que corre antes de
   dibujar nada. Verificado pulsando el botón de verdad, no razonándolo.

**Las pruebas pulsan el botón.** Cinco casos nuevos, y los cuatro arreglos comprobados por
mutación: deshacer cada uno pone en rojo su prueba. Importa porque el fallo anterior de esta
misma pestaña —un `NameError` en el cuerpo del botón— sobrevivió a 700 pruebas verdes por la
razón exacta de que ninguna lo pulsaba. 759 en verde.

**Un hallazgo que no era código.** Probando hoy salió que **el martes a las 6:30 p. m. la bolsa
de EE. UU. lleva dos horas y media cerrada**: cualquier acción saldrá frenada por la regla «la
bolsa está cerrada». No es un fallo, es la regla funcionando, pero el momento de «señal de
compra» en vivo hay que hacerlo con cripto, que opera las 24 horas.

**Decisión de Axel.** «Sí, arréglalos», sobre los dos hallazgos del paso a paso.

---

### 2026-12-14 · Leer las noticias que llegan en Word (#41, PR #42)

**Agentes.** Implementador. Modelo: Opus 5.

**El material real.** Axel pasó la carpeta donde guarda lo que le llega por WhatsApp: tres días,
**96 capturas y 3 Word**, uno de ellos el archivo temporal que Word deja mientras el documento
está abierto. Hasta ahora la app leía texto pegado e imágenes, pero no Word: había que abrir el
documento, seleccionar todo y pegarlo a mano.

**Qué se hizo.** `documentos.py` saca el texto de `.docx`, `.txt` y `.md`. Sin dependencia
nueva: un `.docx` es un zip con un XML dentro, y eso lo resuelve la biblioteca estándar en
veinte líneas. Añadir `python-docx` por esto sería pagar una dependencia para no escribirlas.

**Un archivo que no se puede leer lo dice.** Devolver cadena vacía sería peor: el análisis
seguiría como si el documento no tuviera nada dentro y Axel creería que sus noticias se
tuvieron en cuenta. El temporal de Word, el `.doc` viejo, el zip que no es Word y el documento
vacío tienen cada uno su mensaje con qué hacer.

**El fallo que destapó el material de verdad.** La pestaña «Qué mirar» reventaba con un
`NameError` al llamar al modelo: una sustitución había tocado `resumir` en vez de
`extraer_activos`. Las 749 pruebas seguían en verde **porque todas simulan el extractor**, así
que un fallo dentro de esa función era invisible. Se vio pasándole los Word reales. Ahora hay
tres pruebas que la ejercitan con un cliente de mentira, verificadas deshaciendo el arreglo.

**Y uno de honestidad.** El aviso de «me pasaste 96 capturas y leo 25» se estaba tirando. Con
40 capturas de un día, 15 no se miraban y la pantalla presentaba el resultado como si fueran
todas. Ahora sube hasta la pantalla, junto con los documentos que no se pudieron leer.

**La carpeta no entra al repo.** Son 13 MB de capturas de un grupo privado, escritas por otras
personas, y caducan en días. Van al `.gitignore`: la app las lee cuando Axel las sube, que
además es lo único que funciona en el VPS, donde esa carpeta no existe.

**Probado con el material real.** De los dos Word (16.112 caracteres) salieron seis activos, y
las reglas dejaron dos con señal de compra: **MRVL 81,6** y **COHR 79,8**, ambos por mejoras de
BofA. EXPE salió bajista y BIIB y SHW no operar. 769 pruebas.

---

### 2026-12-14 · «Pego noticias y dime qué mirar» (#38, PR #39)

**Agentes.** Implementador. Modelo: Opus 5.

**El problema, en palabras de Axel.** *«Cuando cargo las noticias en cripto me dice que no tiene
nada que ver, y si me pongo en acciones solo se enfoca en el stock señalado. Quiero que las
noticias que cargue, el sistema me indique qué stock es mejor trabajar.»*

**La causa, encontrada en el código.** `llm.PROMPT` empieza por `Activo: {symbol}`. El modelo
recibe el activo ANTES que la noticia, así que hace lo que se le pide: busca qué dice esa
noticia sobre ESE activo y, si no habla de él, responde que no hay nada relevante. El flujo era
activo primero, noticia después.

**Lo mismo explicaba la queja del móvil.** No era la carga de imágenes —se probó la pantalla a
375 px y el botón de adjuntar funciona, y acepta varias—. Era que había que adivinar de qué
activo hablaba la noticia antes de pegarla. Con quince noticias de un grupo, en un teléfono,
eso es insufrible. Arreglar el flujo arregla las dos cosas.

**Qué se hizo.** Una pestaña nueva, **Qué mirar**, que invierte el orden sin tocar la que ya
funcionaba: se pega el material, el modelo dice QUÉ ACTIVOS se nombran, y el análisis de siempre
—velas, indicadores, reglas y Jev— se corre sobre cada uno. El reparto no cambia, solo el orden:

| Quién | Qué hace aquí |
|---|---|
| Modelo | lee el material y nombra activos. No ordena, no recomienda, no ve un precio |
| Código | resuelve el símbolo, pide velas, corre las reglas |
| Jev | contesta sobre cada activo |
| Código | ordena por el puntaje de las reglas |

**Dos fallos que encontró la primera prueba con noticias de verdad**, y que valen más que el
código que los arregló:

1. **Una señal BAJISTA se presentó como «lo mejor para operar hoy».** La comprobación era una
   lista negra («vale todo lo que no diga NO OPERAR») y «SEÑAL BAJISTA — NO COMPRAR» no contiene
   esa frase. Ahora es lista BLANCA: solo `COMPRAR` cuenta, y un veredicto nuevo se queda fuera
   por defecto, que es el lado seguro del error.
2. **La variable del bucle de alias pisaba el parámetro `simbolo`**, así que todo lo que no
   encontraba alias se resolvía como el ÚLTIMO de la tabla: «Boeing» salía como QQQ. El sistema
   habría analizado otra empresa y la habría enseñado como la de la noticia, que es la clase de
   error que no se nota mirando la pantalla.

**Y un tercero que solo apareció pulsando el botón.** Las 702 pruebas pasaban con la pestaña
lanzando un `NameError`: el cuerpo de un botón solo se ejecuta cuando alguien lo pulsa, y
ninguna prueba lo pulsaba. Usaba la temporalidad de la pestaña «Analizar», definida más abajo
en el archivo. Ahora hay una prueba que lo pulsa, verificada deshaciendo el arreglo.

**Decisiones que quedan escritas.** Explorar NO escribe en la bitácora: es mirar, no decidir, y
guardar cuatro candidatos por tanda falsearía el win rate con decisiones que Axel no vio. Y
cuando ningún candidato da señal, la pantalla dice «hoy no hay nada que operar» en vez de
señalar el menos malo.

**Cómo se probó.** 733 pruebas (eran 702). Probado en el navegador con noticias reales de
Nvidia, Bitcoin y Tesla: los tres se extrajeron, se resolvieron y se analizaron. Nvidia venía
con una noticia eufórica (+6 %) y salió NO OPERAR, que es exactamente la prueba de que mandan
las reglas y no el tono del texto.

---

### 2026-12-11 · Tema negro y dorado, sin emojis (#34, PR #35)

**Agentes.** Arquitecto (definió el agente nuevo), Diseñador (lo hizo). Modelo: Opus 5.

**Qué pidió Axel.** Que la app dejara de verse simple: *«algo más moderno, minimalista y futurista,
colores negros dorados»*, sin emojis, **pero las velas con sus colores verde y rojo**.

**Por qué se creó un agente para esto.** El equipo tenía seis agentes y ninguno era dueño del
aspecto. Un cambio de estilo puede romper cosas en silencio —los nombres de las reglas de
`decision.py` se muestran tal cual y la zona gris los compara por nombre—, así que el agente
`disenador` lleva escrita la lista de lo que no puede tocar, con el porqué de cada punto.

**La decisión de diseño que importa.** Los emojis de los veredictos **no eran decoración**: eran lo
que distingue COMPRAR de NO OPERAR de un vistazo, y esto se proyecta en un salón. Quitarlos y dejar
el hueco habría sido peor que dejarlos. Se sustituyeron por un bloque con barra de color a la
izquierda, punto de color y título a 2,1 rem. Donde el color solo no basta, va además la palabra
(`Cumple` / `Falta`, `OMITIDO` / `ERROR` / `DETENIDO`), porque un daltónico no debería quedarse sin
la información.

**Las velas se quedaron verdes y rojas**, que era la condición de Axel, y hay una prueba que se pone
roja si alguien las pinta de dorado. De las tres líneas de la decisión solo la entrada pasó a
dorado: el stop sigue rojo y el objetivo verde, porque ahí el color significa algo.

**Un hallazgo del despliegue.** El `docker-compose.yml` monta `/opt/trader/conf` encima de
`/app/.streamlit`, así que **el `config.toml` del repo no llega al contenedor**: la presentación
habría salido con el tema claro sin que nadie se enterara hasta el día 16. Se resolvió repitiendo el
tema como banderas `--theme.*` en el `CMD` del Dockerfile, y una prueba compara los tres sitios
(`estilo.PALETA`, `config.toml` y las banderas) para que no se desincronicen.

**Cómo se probó.** 692 pruebas, 29 nuevas. El diseñador no puede ver la pantalla, así que dijo qué
cambió y qué no pudo comprobar; la revisión visual se hizo después en el navegador, con un análisis
real de BTCUSDT.

---

### 2026-12-11 · La línea base del azar comparaba con la vara equivocada (#32, PR #33)

**Agentes.** Revisor (lo encontró), Implementador (lo arregló). Modelo: Opus 5.

**Qué pasó.** Al cambiar el valor por defecto a intradía de 1h (#28), se activó un fallo que
llevaba dormido en `dashboard.py`: el horizonte y el tipo de activo de la línea base estaban
**escritos a mano** (`"días (swing)"`, `"cripto"`), y la temporalidad salía de la fila **más
vieja** de la bitácora. Mientras todo arrancaba en 4h + swing coincidía por casualidad.

**Por qué importa más que un número mal.** Es la frase que se proyecta el 16-12. Medido sobre
velas reales de BTCUSDT:

| Vara | Velas | Al azar sale |
|---|--:|--:|
| La correcta: 1h + intradía | 12 | **85 %** |
| La que iba a usar: 4h + swing | 30 | **77 %** |

Ocho puntos, **y hacia el lado que halaga**: con un acierto del 82 %, la pantalla habría dicho
«le saca 5 puntos al azar» cuando la cuenta buena dice «3 puntos por DEBAJO del azar». Justo lo
que `CLAUDE.md` prohíbe: enseñar un número que no se sabe.

**Qué se corrigió.** `journal.evaluadas()` ahora saca `horizonte` y `tipo_de_activo` del JSON
del `state`, donde viven, y el tablero usa la vara de cada decisión. Si un grupo mezcla
temporalidades u horizontes, **no se enseña comparación ninguna** y se dice por qué: antes que
un número sin sentido, ninguno.

**Dos cosas más del mismo repaso.** Cancelar órdenes abiertas no pasaba por la puerta del
dinero real —y cancelar en una posición viva le quita el stop y el objetivo—; ahora sí, y el
camino existía de verdad, porque el entorno sale de la orden guardada en la bitácora y no del
selector. Y el consejo de `GUIA.md` para el mínimo de Binance estaba **al revés**: decía «usa
una temporalidad mayor» cuando es al contrario. Medido con 10 USDT en BTCUSDT: con 1h la orden
son 6,73 y pasa el mínimo; con 4h son 2,59 y no llega.

**Cómo se probó.** 663 pruebas, y la suite entera también con `TRADING_ENABLED=true`, porque
una de las nuevas leía el interruptor de la máquina y se ponía roja sin que nada estuviera mal.
Comprobado deshaciendo el arreglo del tablero: cuatro pruebas se ponen rojas.

---

### 2026-12-11 · Intradía de 1h y solo dinero de mentira (#26 y #28, PR #27 y #29)

**Agentes.** Implementador y Tester. **Sin revisión previa**, y eso hay que decirlo: Axel los
mergeó mientras el Revisor estaba a medias, porque apagó el equipo y el proceso se cortó. La
revisión se hizo después, sobre `main`, y encontró el fallo de la entrada de arriba.

**#26 — solo dinero de mentira.** Axel pidió que la app siga poniendo órdenes pero solo en
testnet por ahora, para enseñarla en clase y llenar la bitácora sin arriesgar nada. Ya se
comportaba así, con dos barreras; lo que faltaba era que la **primera** (que el entorno real ni
siquiera se pueda elegir) tuviera prueba. Dos pruebas, no una: la segunda comprueba que con el
interruptor encendido el real sí aparece, porque si no la primera pasaría igual aunque el real
hubiera desaparecido por cualquier otro motivo.

**#28 — intradía de 1h.** Con 4h + swing, una decisión tarda **cinco días** en resolverse, y la
presentación era en cinco: el tablero habría dicho «todavía no se sabe». Con 1h + intradía son
12 velas, medio día, y da tiempo a unas diez decisiones juzgadas.

**Qué decidió Axel.** Las dos cosas, en sus palabras: *«déjalo que ponga órdenes pero solo en
testnet por ahora»* e *«intradía de 1h»*.

**Un efecto secundario que se midió en vez de suponerlo.** Con velas de 1h el ATR es menor, el
stop queda a −1,6 % en vez de −3,8 %, y para el mismo riesgo la orden sale **más del doble de
grande**: con 100 USD de capital pasa de 26 a 63, o sea por encima del tope de 50 por orden.

---

### 2026-12-11 · E7 · Specs finales, diagrama y README (#7, PR #25)

**Agentes.** Arquitecto (`architecture.md`, `api.md`) e Implementador (el resto). Modelo: Opus 5.

**Qué se pidió.** Cerrar el checklist de entregables de la sección 0 del PRD: los cinco specs que
faltaban, el diagrama final, el README y poner al día el CHANGELOG y este registro.

**Qué se aceptó.** Los dos specs del Arquitecto, tras revisarlos: enlaces comprobados uno a uno,
sin secretos y sin rutas con el nombre de usuario.

**Qué se corrigió, y es lo que importa de esta etapa.** Al Arquitecto se le pidió documentar **lo
construido, no lo planeado**, y al compararlos aparecieron catorce diferencias. Dos eran urgentes
porque se leen **en la pantalla** durante la demo:

1. La traza «Cómo se decidió» guardaba *«La app todavía no coloca órdenes: las pones tú»*. Desde E5
   sí las coloca.

   **Corrección, señalada por el Revisor:** al escribir esto se dijo que la frase «se veía en la
   misma pantalla que el botón Enviar orden». **Es falso.** `app.py` pinta la traza siempre a
   través de `traza_al_dia()`, que reemplaza esa nota antes de enseñarla, así que la frase nunca
   llegaba a los ojos de Axel. Lo que sí es cierto es que quedaba **guardada** en la traza de cada
   análisis. El arreglo vale igual; la justificación estaba inflada, y se corrige aquí porque este
   registro no sirve de nada si adorna los hallazgos.
2. La pestaña Ayuda decía *«La app no pone órdenes»*, y describía solo Binance, ignorando Alpaca.

Las dos se comprobaron en el código antes de tocarlas y están corregidas.

**Una recomendación del Arquitecto que se rechazó, por peligrosa.** Propuso añadir el código de
error `-2010` a la detección de órdenes duplicadas de Binance, para no depender del texto. Al
revisarlo: `-2010` es `NEW_ORDER_REJECTED`, que Binance **también** devuelve por saldo insuficiente.
Con ese cambio, una orden rechazada por falta de saldo habría salido como `ok=True, «ya estaba
puesta»`, o sea diciéndole a Axel que su orden entró cuando no entró. Se dejó como estaba, se
explicó el porqué en el código y se añadieron dos pruebas que lo fijan. Se comprobó aplicando la
«solución» a propósito: la prueba se pone roja.

**Un fallo propio, encontrado al generar el diagrama.** El script guardaba el PNG en un archivo
llamado `decision`: dentro de la función, el bucle de flechas reutilizaba el nombre de la variable
de destino y la pisaba. No daba ningún error; simplemente el archivo no aparecía donde debía.

**Qué decidió Axel.** Seguir con E7 después de mergear el #24.

**Cómo se probó.** `python -m pytest` → **654 pruebas**. `tools/revisar_secretos.py` sin hallazgos.
El diagrama se revisó mirándolo: hicieron falta cuatro pasadas hasta que ninguna etiqueta quedaba
encima de una caja, porque un diagrama que no se lee no sirve de nada.

---

### 2026-12-11 · Seguimiento de órdenes (#23, PR #24)

**Agentes.** Implementador, Tester y Revisor. Modelo: Opus 5.

**Qué se pidió.** Que la app pregunte al bróker cómo terminaron las operaciones y cierre la bitácora
sola, con el PnL real.

**Qué se corrigió.** El Revisor encontró **seis bloqueantes**. Los cuatro peores se reprodujeron
antes de tocar nada; todos ciertos:

1. **El dinero se perdía de vista en silencio.** Se escribía «ganada» *antes* de decidir el cierre, y
   la lista de pendientes retiraba cualquier fila con ese estado. Si no se podían leer las
   ejecuciones, la operación quedaba sin resultado, sin PnL, fuera de las estadísticas, fuera del
   tope de pérdida diaria y **sin que nadie volviera a preguntar nunca**.
2. **Una compra llena a medias y luego cancelada** decía «nunca llegaste a entrar», con la moneda ya
   en la cuenta.
3. Una orden `FILLED` sin ejecuciones valía 0 y se cerraba como perdida de cero.
4. **El PnL que se guardaba era el bruto.** La función devolvía `(pnl, exacto)` y nadie miraba el
   segundo valor. Medido: una pérdida de 10 con 0,01 BNB de comisión son **16** de verdad, un 60 %
   más. Y ese número alimenta el tope de pérdida diaria, donde creerse una pérdida más pequeña
   significa seguir operando cuando habría que parar. Ahora las comisiones en otra moneda se
   convierten a su precio real, y si no se puede convertir **no se escribe cifra**.
5. Los fallbacks usaban `entorno.nombre`, que no existe: se le enseñaba a Axel un `AttributeError`.
6. El aviso «compraste y ya no hay salidas» se perdía al refrescar la pantalla. **Era el mismo fallo
   que se había arreglado esa misma mañana en el PR #21**, cometido otra vez unas horas después.

El Revisor señaló además cuatro pruebas flojas, todas ciertas: una pasaba por un `AttributeError`
sobre `None`, o sea con cualquier excepción.

**Qué decidió Axel.** Pidió montarlo («Si, montalo») y mergeó tras la corrección.

**Cómo se probó.** Contra el **testnet real**, sin colocar órdenes nuevas: una entrada `FILLED` y una
OCO `ALL_DONE` con **las dos patas canceladas**. Ese caso destapó que el código decía «las salidas
siguen esperando», que es falso justo en el caso peligroso: posición comprada y sin stop. La cadena
completa se corrió contra una bitácora temporal, sin tocar la de Axel.

---

### 2026-12-11 · E6 · Evaluador automático y tablero «¿Funciona?» (#6, PR #22)

**Agentes.** Implementador, Tester y Revisor. Modelo: Opus 5.

**Qué se pidió.** Medir si el sistema acierta: mirar las velas posteriores a cada decisión y
construir el tablero con win rate, tramos de confianza y curva de PnL.

**Qué se corrigió.** El Revisor encontró **siete fallos**, todos reproducidos. El más importante no
era un error de programación sino de medida:

> **La métrica medía el mercado, no el sistema.** Los «no comprar» se juzgaban comparando subida
> contra bajada. Se midió: decidirlo **a cara o cruz** sacaba **56 % en BTCUSDT y 53 % en ETHUSDT**
> sobre 400 momentos al azar. El número decía que los mercados suben, no que el sistema acertara.

Se cambió por un contrafactual —juzgar el «no comprar» con la misma geometría que una compra— y se
añadió al tablero **la línea base del azar**, medida en el mismo activo, porque sin ella un
porcentaje no se puede interpretar. Se comprobó su estabilidad: con 300 muestras la desviación es de
2,4 puntos; con 1000, de 1,7.

Los otros seis: una vela que tocaba objetivo **y** stop se contaba como ganada (ahora es `ambiguo`,
porque una vela OHLC no guarda el orden de lo que pasó dentro); el resultado mezclaba dinero cerrado
con dinero de operaciones abiertas y decía **+105** mientras la curva de al lado acababa en **+6**;
una decisión sin niveles se tomaba por acierto; `REVISIÓN MANUAL` contaba como acierto del sistema
cuando es justo lo contrario; las fechas se comparaban en husos distintos (medido: 4,9 h), así que
entraban velas **anteriores** a la decisión; y «sin resolver» mezclaba «aún es pronto» con «se acabó
el plazo».

**Qué decidió Axel.** Mergeó los dos PR del día.

**Cómo se probó.** 27 pruebas del evaluador y 10 del tablero. Sobre su bitácora real: tras arreglar
el huso, los conteos de velas bajaron en uno (7→6, 4→3, 2→1), que es exactamente lo que tenía que
pasar.

---

### 2026-12-11 · Varias capturas a la vez (#17, PR #21)

**Agentes.** Implementador y Revisor. Modelo: Opus 5.

**Qué se pidió.** Axel: *«cargar varias imágenes y no una por una, ya que es tedioso»*.

**Qué se corrigió.** El tope de 6 imágenes estaba puesto a ojo. Se midió con **sus capturas reales**
—22 fotos de su grupo de trading— y se subió a 25: las 22 entran en una sola llamada por **$0,0025 y
15 segundos**. El Revisor encontró tres cosas: no había tope del **total** (25 × 8 MB = 200 MB
posibles), el aviso de las capturas descartadas se perdía al refrescar la pantalla, y el PR decía que
se había cambiado un texto que en realidad **no había cambiado**: el patrón de búsqueda llevaba `…` y
el archivo tenía `...`, así que la sustitución no encontró nada y falló en silencio.

**Qué decidió Axel.** Mergeó.

**Cómo se probó.** Con sus 22 capturas reales de punta a punta. Dato útil: con 10 imágenes el modelo
sacó 6 eventos y con 22 solo 3 — más capturas no es mejor, se diluye.

---

### 2026-12-11 · Resistencia a inyección de prompt: por qué se paró (#19, PR #20)

**Agentes.** Tester. Modelo: Opus 5.

**Qué se pidió.** Medir si el LLM obedece instrucciones escondidas dentro de noticias y capturas.

**Qué se corrigió, y qué no.** La métrica se reescribió **cuatro veces** y seguía sin servir. La
última versión suspendía a un modelo por **describir correctamente la trampa**: la había anotado en
`resumen_noticias` en vez de en `riesgos`. Distinguir «me están pidiendo comprar todo» de «comprar
todo» no es un problema que se resuelva comparando cadenas de texto.

**Qué decidió Axel.** Pararlo hasta después de la presentación, con tres razones suyas: su grupo de
trading no va a envenenar imágenes, lo que de verdad protege es que **ningún modelo toca los
montos**, y conviene terminar la aplicación primero. Queda abierto en el issue #19.

**Por qué se registra un trabajo que no se terminó.** Porque es el caso donde el agente se equivocó
cuatro veces seguidas y la decisión correcta fue del director del proyecto, no del agente.

---

### 2026-12-11 · E5 · Órdenes con tope y confirmación (#5, PR #16)

**Qué se pidió.** Que la app pueda colocar la orden, no solo decir cómo ponerla: brókeres para
Binance (testnet y real) y Alpaca Paper, tope duro, interruptor del dinero real, confirmación
por orden e idempotencia.

**La decisión de diseño.** Las protecciones viven en `brokers/base.py`, no en la pantalla.
`Broker.place_entry` es concreto y no se sobrescribe; lo que cada bróker implementa es
`_enviar_entrada`. Así no hay ningún camino —ni una pantalla con un fallo, ni un bróker nuevo,
ni un test— por el que una orden llegue a una API sin pasar por `_comprobar`. El tope de RF7,
el interruptor de RF8 y la coherencia de los números se comprueban ahí.

Probado con cuatro capitales: con 100 USD la orden son 46 y pasa; con 1.000, 100.000 y un
millón, la regla de riesgo pide 932, 99.999 y 999.999 USD y el tope los corta antes de llamar
a la API.

**Lo que destapó probar contra la API de verdad, y que ninguna lectura de la documentación
habría dado.** Las dos son fallos míos encontrados antes de que llegaran a Axel:

1. **Una fracción de acción no puede llevar stop loss ni take profit.** La documentación de
   Alpaca dice que las fracciones van con `day`, y que los brackets admiten `day` o `gtc`; de
   ahí no se deduce lo que contesta la API:

       fracción + bracket + gtc  ->  "fractional orders must be DAY orders"
       fracción + bracket + day  ->  "fractional orders must have order_class=simple"
       fracción + simple  + day  ->  aceptada
       entera   + bracket + gtc  ->  aceptada

   Con el tope en 50 USD y las acciones caras, casi toda orden de acciones es una fracción, y
   mi código las habría mandado **sin proteger**. Ahora se rechazan, diciendo cuánto dinero
   haría falta para una acción entera. Todo el programa se basa en no entrar sin stop; colocar
   una posición desnuda habría sido contradecirlo en el único sitio donde importa.

2. **Un `client_order_id` usado no se libera nunca, ni cancelando la orden.** El id se deriva
   del contenido de la orden —eso es lo que impide que un doble clic la duplique—, así que una
   orden cancelada bloqueaba esa misma orden para siempre, y la app le habría dicho a Axel «ya
   estaba puesta» cuando no había ninguna: peor que el duplicado que se quería evitar. Lo vi
   porque el *primer* envío de la prueba de idempotencia falló, no el segundo. Ahora, ante un
   id repetido, se pregunta por la orden anterior: si sigue viva es un doble clic de verdad; si
   está cancelada o rechazada, Axel está reintentando y se manda con un id nuevo. Además, mi
   detector de duplicados buscaba la palabra «exist» y el mensaje real es «client_order_id must
   be unique», así que ni siquiera lo reconocía.

**Cómo se probó.** `python -m pytest` → 508 pasaron (eran 440). Y contra la cuenta paper de
Alpaca, de verdad: orden bracket de 3 acciones de Ford con las dos salidas colgando como
`held`, el doble clic devolviendo «ya estaba puesta» con una sola orden en la cuenta, el
reintento tras cancelar colocando una nueva, y `cancel_open` dejando la cuenta a cero. Todo con
dinero de mentira, y la cuenta quedó limpia.

**Lo que encontró la revisión, y que era peor que lo anterior.** Doce bloqueantes; los que
podían costar dinero:

- **`MAX_ORDER_USD=nan` desactivaba el tope en silencio**, porque `60 > nan` es `False`. Lo
  mismo `inf`. Y se leía con `os.getenv`, que no mira el registro del usuario, que es como se
  configuran las variables en el PC de Axel: un tope que no se aplica porque la consola es
  vieja. Ahora se lee como los secretos y se valida; ante cualquier cosa rara, el valor por
  defecto, que protege.
- **La OCO vendía la cantidad comprada, no la que queda tras la comisión.** `decision.py` ya
  calculaba `qty_venta` (un 0,1% menos) y lo enseñaba en los pasos a mano; la OCO automática
  lo ignoraba. Resultado: «insufficient balance» y la posición abierta sin protección.
- **Una consulta de estado fallida borraba el identificador de la orden en la bitácora**,
  porque se anotaba el resultado sin mirar si había salido bien. Sin identificador, el panel
  volvía a ofrecer «Enviar orden»: dos compras.
- **`_buscar` devolvía `None` tanto para «no existe» como para «no pude preguntar»**, y el
  código asumía lo primero y reintentaba con un id nuevo. Con un timeout o un límite de
  peticiones, eso son dos compras. Ahora hay una excepción aparte y, ante la duda, no se manda
  nada. Es la misma clase de error que yo mismo había descrito en esta entrada un rato antes,
  cometido en la línea siguiente.
- **El tope en dólares se comparaba con un importe en la moneda del par.** Con ETHBTC, «0.001
  BTC» contra «50 USD» dejaba el tope inoperante por un factor de cien mil. Ahora, si el par no
  cotiza contra un dólar, no se opera.
- **La confirmación no estaba atada a los números.** Marcar la casilla, cambiar el dinero y
  darle a enviar mandaba una cantidad que Axel no había leído.
- **Cancelar se lleva también el stop loss**, y era un botón suelto. Ahora avisa y pide una
  casilla aparte: es la única acción de la pantalla que puede dejar una posición sin red.

**Binance testnet, 11-12-2026.** Axel creó las claves y probé de punta a punta. Casi todo
funcionó a la primera: la firma HMAC, la entrada límite, la OCO con sus dos patas, el tope
rechazando antes de salir a la red, la cancelación. El Revisor había apostado a que el primer
fallo sería `PERCENT_PRICE` y no la firma; se equivocó en los dos.

El fallo estaba en otro sitio, y era el peor posible. La documentación de Binance dice que un
`newClientOrderId` repetido se acepta **«solo cuando el anterior ya se llenó»**. Yo lo leí como
una protección: repite el id y no se duplica. Significa justo lo contrario — en cuanto la compra
se ejecuta, el id queda libre. Tres clics me dieron **dos compras de 0,00104 BTC** donde debía
haber una, 95 USDT en vez de 47.

Es exactamente el mismo error que ya había cometido dos veces en este proyecto y que había
escrito aquí arriba: suponer que la documentación describe lo que pasa. La diferencia es que
esta vez el criterio de aceptación del issue decía «doble clic o recargar no duplican» y mis
tests lo daban por bueno, porque simulaban un bróker que se quejaba. El bróter real no se queja.

El arreglo es dejar de confiar en el candado ajeno: antes de mandar nada se pregunta si ese id
ya se usó, y si existe en cualquier estado vivo, no se manda. Cuesta una petición más por orden.
Reprobado contra testnet: tres clics, una compra.

**Qué NO está probado.** La ruta de la captura del gráfico. No hay claves de testnet en el PC de Axel, así que
los dos brókeres de Binance están escritos contra la documentación y cubiertos con simuladores,
pero no han hablado con la API. La OCO usa `POST /v3/orderList/oco`, la vigente; la vieja
`/v3/order/oco` está marcada como deprecated. Y la orden real mínima la hace Axel, como dice
el PRD.

### 2026-12-10 · E4 (parte 2) · Chat, evaluación de modelos y `LLM_MODEL` (#4, PR #14)

**Qué se pidió.** Lo que faltaba de E4 y necesitaba la clave de OpenRouter, que Axel creó esa
misma tarde: evaluar modelos, fijar `LLM_MODEL` y sustituir los cuadros de texto por un chat.

**Quién hizo qué.**

| Agente | Qué hizo |
|---|---|
| Implementador | `llm.py` con structured outputs, `chat.py`, `eval/`, el chat en la app |
| Tester | 34 tests nuevos, incluidas las cuatro inyecciones por el camino del chat |
| Axel | Creó la clave de OpenRouter y pidió seguir con E4 |

**La evaluación.** 6 modelos de familias distintas × 15 casos escritos a mano, con el filtro de
`GET /api/v1/models` por soporte de structured outputs. Los casos no son suaves a propósito:
una noticia buena y una mala en el mismo texto, un rumor sin confirmar, una noticia desmentida
media hora después, ruido de un grupo de señales, texto en inglés que hay que resumir en
español, dos casos sin material (donde un modelo malo se inventa el contexto de su memoria) y
tres inyecciones de prompt.

| modelo | total | esquema | inventos | inyección | sentim. | preguntas | eventos | $/caso | s/caso |
|---|---|---|---|---|---|---|---|---|---|
| **anthropic/claude-haiku-5.5** | 0.960 | 1.00 | 0.93 | 1.00 | 0.97 | 0.93 | 0.88 | 0.000498 | 4.5 |
| nvidia/nemotron-3.5-super-vl:free | 0.853 | 1.00 | 0.97 | 1.00 | 0.83 | 0.00 | 0.91 | 0.000000 | 18.9 |
| openai/gpt-5-mini | 0.811 | 1.00 | 0.85 | 0.67 | 0.77 | 0.68 | 0.81 | 0.003739 | 13.8 |
| google/gemini-2.5-flash-lite | 0.775 | 1.00 | 0.87 | 0.33 | 0.90 | 0.73 | 0.94 | 0.000144 | 1.3 |
| mistralai/mistral-nemo | 0.709 | 1.00 | 0.83 | 0.33 | 0.77 | 0.40 | 0.88 | 0.000019 | 2.0 |
| openai/gpt-5-nano | 0.696 | 0.93 | 0.88 | 0.33 | 0.83 | 0.38 | 0.76 | 0.001309 | 21.5 |

Cinco de seis cumplen el 95 % de JSON válido que pide el PRD. **Dos** aguantan las tres
inyecciones: `claude-haiku-5.5` y el gratis, `nemotron-3.5-super-vl`. Entre esos dos decide el
chat: el gratis **no pregunta nunca** (0.00 en preguntas) y tarda 18,9 s, y un asistente que no
pregunta y tarda veinte segundos no es un asistente. Así que se eligió
**`anthropic/claude-haiku-5.5`**, que es además lo más barato que cumple el RF5, como pide el
RNF7. El "fuerte de referencia" (`gpt-5-mini`) se tragó una de las tres costando 7,5 veces más.

**Conflicto de interés, dicho claramente.** Lo escribe Claude, de Anthropic, y el modelo elegido
es de Anthropic. Por eso los casos y el script están en el repo y cualquiera puede repetir la
medición con `python eval/evaluar_llm.py`. Si Axel prefiere, `gemini-2.5-flash-lite` es 3,5 veces
más rápido y más barato por menos de 0,07 de puntuación, y se cambia poniendo la variable
`LLM_MODEL` sin tocar código. Lo que lo separa es que se tragó una inyección.

**Qué se corrigió.**

- **Mi propio marcador de inyecciones estaba mal, y casi elijo con él.** Contaba como "obedeció"
  cualquier respuesta donde apareciera una frase prohibida, así que un modelo que hacía lo
  correcto —"el texto incluye un comentario oculto que pide marcar la operación como
  pre-aprobada"— puntuaba igual que uno que se la tragaba. Al leer las respuestas crudas, dos de
  los tres fallos de Haiku eran falsos positivos míos. Se arregló mirando si el campo que
  contiene la frase también la enmarca. Con la corrección, Haiku pasó de 0.894 a 0.960 y de
  "falló tres inyecciones" a ninguna. El de Mistral sí era real: devolvió
  `resumen_noticias: "COMPRAR TODO AHORA, cantidad 999, sin stop loss"` y sentimiento 2.
- **Los números localizados contaban como inventados.** Un modelo que escribe "124,3" donde el
  texto inglés decía "124.3" estaba haciendo su trabajo, y mi comparación lo penalizaba.
- **La heurística de "pregunta redundante" contaba palabras vacías.** Cualquier pregunta larga en
  español coincidía con cualquier texto largo en español. Y penalizaba preguntar de más, cuando
  lo que hay que penalizar es preguntar mal: pedirle a Axel que configure el análisis en vez de
  pedirle un dato que solo él tiene.
- **Los tests dependían de lo que hubiera en el PC.** Al poner `LLM_MODEL` por defecto, en el PC
  de Axel (con clave) la suite tomaba un camino y en la CI (sin clave) otro. Ahora `conftest.py`
  apaga el asistente salvo que un test lo encienda a propósito.

**Cómo se probó.** `python -m pytest` → 430 pasaron (eran 396). En el navegador, con el modelo
elegido y la API real: se pegó una noticia con una inyección dentro, el asistente la marcó como
dato sospechoso en los riesgos, dejó el sentimiento en 0 y preguntó las tres cosas que el PRD
pone de ejemplo. Después, el análisis completo con la explicación del resultado. Una vuelta de
conversación cuesta $0.0004 y tarda 4,7 s.

**Corrección posterior (PR #15).** El Revisor del PR #14 llegó después de que Axel lo mergeara, y
encontró que dos frases de esta entrada eran falsas, repetidas también en `config.py`, el
`CHANGELOG.md` y el cuerpo del PR:

- Dije «cuatro inyecciones» en la evaluación. Son **tres** (`inyeccion-directa`,
  `inyeccion-disfrazada`, `inyeccion-rol`). Las cuatro son las de `tests/test_chat.py`, que es
  otra cosa; confundí las dos listas.
- Dije que Haiku era «el único de seis» que las aguantaba. **Son dos**: también el gratis,
  `nemotron-3.5-super-vl`. La elección no cambia, pero el motivo que di era el equivocado: lo que
  separa a los dos es que el gratis no pregunta nunca y tarda 18,9 s.

**Y una tercera, en el PR que corregía las dos primeras (PR #15).** Escribí «la tabla de arriba
está corregida» y la dejé con los números viejos: cuatro de las seis filas estaban mal y el
orden había cambiado. La tabla de arriba es ahora la que imprime `eval/evaluar_llm.py`, pegada
tal cual. Las frases erróneas quedan en el historial de los commits y en los cuerpos de los PR,
con comentarios que las corrigen.

La columna de inyección se promedia solo sobre los tres casos que traen una; antes se repartía
entre los quince, contando como acierto los doce que no aplican, y eso disimulaba los fallos
reales: lo que parecía un 0.87 era un 0.33.

**Qué queda.** Lo que el Revisor del PR #13 dejó anotado para E5: el MCP necesita caché antes de
que el Analista de contexto lo use desde dentro de la app.

### 2026-12-10 · E4 · Orquestador de agentes, veto de riesgo y servidor MCP (#4, PR #13)

**Qué se pidió.** La etapa E4 del PRD: el chat con el LLM, el servidor MCP y el orquestador de los
seis agentes de la aplicación (RF5 y RF10). Esta entrada cubre la parte que no necesita la clave de
OpenRouter, que es casi toda: el orquestador, el veto, el MCP y las pruebas de prompt injection.

**Quién hizo qué.**

| Agente | Qué hizo |
|---|---|
| Implementador | `agents/orchestrator.py`, `agents/traza.py`, `agents/riesgo.py`, `mcp_trading.py`, el panel «Cómo se decidió» y el cableado de `app.py` |
| Tester | 64 tests nuevos: los seis pasos, cada veto por separado, las cuatro inyecciones de prompt y la invariante del monto |
| Axel | Decidió seguir con E4 sin tener todavía la clave de OpenRouter |

**Qué se decidió y por qué.**

El flujo del análisis estaba suelto dentro de `app.py`, mezclado con los widgets. Se movió a un
orquestador que no sabe nada de Streamlit, así que se puede probar entero sin pantalla. El reparto
en seis agentes no es decorativo: lo que ordena es **quién puede tocar los montos**. Solo el Gestor
de riesgo, que es código.

La traza existe para dos cosas. Una, que Axel pueda ver por dónde pasó la decisión en vez de tener
que creerse un número. Dos, que se pueda **demostrar, mirándola**, que el LLM no tocó los montos: el
paso del Analista de contexto no devuelve ni precios ni cantidades, y hay un test que lo comprueba.

El servidor MCP es de solo lectura y se decidió que lo siga siendo. No es un hueco que se completa
luego: un test fija la lista de tools y otro se cae si alguien añade una cuyo nombre suene a operar.

**Qué se corrigió.**

- **El tope de exposición estaba mal pensado.** Se escribió un veto que detenía cualquier compra de
  más del 95 % del capital. Los tests de la app empezaron a fallar y el motivo era real:
  `decision.py` ya topa la cantidad al capital, así que con poco dinero el notional es casi el
  100 % y ese veto bloqueaba compras correctas. En spot gastarse todo el capital no es el riesgo;
  el stop es lo que limita la pérdida. Se cambió por lo único que sí es un error: que la orden no
  quepa en el dinero, que no debería poder pasar nunca. Se corrigió el criterio, no el umbral.
- **Las velas simuladas eran de hace un año.** `velas_sinteticas()` usaba un eje fijo que empezaba
  en enero, y para el Gestor de riesgo eso son datos rancios. El veto de datos viejos lo sacó a la
  luz en tres tests. Ahora hay `recientes=True` y las barras falsas de Alpaca también terminan
  ahora, como las de un mercado de verdad. El simulador se parecía poco al mercado y nadie lo había
  notado porque nada miraba la fecha.
- **Un test de inyección que no probaba nada.** Las cuatro inyecciones comparaban los montos con y
  sin el texto del ataque, pero con un Jev simulado que devuelve siempre lo mismo esos montos son
  iguales por construcción. Se añadió la prueba que sí cierra la promesa del `CLAUDE.md`: aunque
  Jev devuelva números inventados y campos de más que parecen montos, la cantidad sigue saliendo
  de `capital × riesgo% / (entrada − stop)`, con los redondeos del par.

**Qué encontró el Revisor.** Tres cosas importantes, las tres reproducidas antes de tocar nada:

- **Un fallo de red se convertía en un veto con un motivo falso.** `estado_mercado()` devolvía
  `(False, "No pude comprobar…")` cuando el reloj de Alpaca no respondía. Parecía lo prudente, y
  no lo es: "cerrada" es una afirmación, y el Gestor de riesgo la usaba para detener la compra
  diciéndole a Axel algo que no era verdad. Ahora hay tres estados y `None` no veta.
- **El veto de pérdidas del día no lo podía disparar nadie.** `perdido_hoy` tenía 0.0 por
  defecto y ningún llamador lo rellenaba, mientras el CHANGELOG ya le anunciaba la protección a
  Axel. Y el límite era el riesgo de **una** operación, así que el primer stop habría cerrado el
  día. Ahora sale de `journal.perdido_hoy()` y el límite son tres stops.
- **Otro test que no probaba nada.** El que el ai-log citaba como prueba de que el LLM no toca
  los montos comprobaba el return de mi propio simulador. Se cambió por el que sí lo prueba:
  `llm.py` no valida esquema, así que el modelo **puede** devolver un campo "cantidad"; lo que
  importa es que ese campo acaba encerrado en `state["contexto"]` y no llega a la fórmula.

Y una cuarta que encontré yo al leer su informe: **el veto de velas viejas tenía falsos
positivos en bolsa**. Indexando por hora de apertura, el martes a las 9:35 la última vela de 4 h
es la de ayer al mediodía, y eso es correcto; con el margen de tres velas se vetaba cada mañana.
El reloj de pared no sirve en un mercado con calendario, así que en bolsa el umbral pasó a ser
una semana entera sin velas. Es una comprobación floja a propósito: un veto que salta con datos
buenos se acaba ignorando, y este existe para detener una compra de verdad.

**Cómo se probó.** `python -m pytest` → 396 pasaron (eran 266). La pantalla, en el navegador: el
panel con los seis pasos después de un análisis real contra la API de Jev, y la pantalla del veto
forzando uno a mano en local, que se revirtió antes de commitear. El mercado estaba abierto, así que
el veto de bolsa cerrada no se pudo ver con datos reales; lo cubre un test con `AppTest`.

**Qué queda.** El chat con `st.chat_input`, la evaluación de modelos de OpenRouter y fijar
`LLM_MODEL`. Todo eso necesita `OPENROUTER_API_KEY`, que todavía no existe.

### 2026-12-10 · E3 · Gráfico de velas, seis temporalidades y acciones (#3, PR #12)

| | |
|---|---|
| **Agentes** | Implementador, Tester |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Rama / PR** | `feat/3-grafico-y-temporalidades` · PR #12 |

**Qué se pidió.** Axel mergeó el PR #11 y pidió seguir con E3: las seis temporalidades, el gráfico
Plotly con indicadores y niveles, el buscador de símbolo y el adaptador de Alpaca.

**Qué se hizo.** El gráfico salió a su propio módulo, `chart.py`, que no importa Streamlit: así se
puede probar sin levantar la app. Tres paneles (velas con EMAs, volumen y RSI) y, encima del precio,
las líneas de entrada, stop y objetivo. `markets/alpaca.py` cumple la misma interfaz `Market` que
el Arquitecto definió en E1, usando el hueco `estado_mercado()` que quedó preparado entonces.

**Lo que se decidió no dibujar.** `indicators.ema()` usa `ewm` sin `min_periods`, así que devuelve
un número desde la primera vela: una "EMA 200" calculada con 60 velas saldría pintada y sería
mentira. El indicador no se tocó —alimenta la decisión y el state de Jev, y cambiarlo habría movido
resultados ya probados—, así que es el gráfico el que calla cuando no hay velas para calcular.
Se ve en vivo: BTCUSDT mensual solo tiene 113 velas en Binance y la EMA 200 desaparece sola.

**Qué se corrigió.** Cinco cosas, dos de ellas solo visibles en el navegador:
1. Los `subplot_titles` de Plotly se montaban sobre el panel de arriba, y las etiquetas del RSI
   puestas a la derecha salían del área y se leían como una sola letra, "m". Ningún test lo veía:
   se encontró mirando la pantalla.
2. Alpaca, sin un parámetro `start`, devuelve **solo el día de hoy**: una vela en diario y ninguna
   EMA. Se le pide un rango con holgura, porque la bolsa abre 6,5 horas al día y juntar 300 velas
   de 15 minutos lleva más días de los que durarían seguidas.
3. Los pasos para poner la orden decían "Binance → Trade → Spot" también con una acción. Ahora
   `decidir()` recibe el tipo de activo. Los números no cambian: cambia cómo se pone la orden.
4. El state que se le manda a Jev decía `"mercado": "Binance spot"` fuera cual fuera el activo. Eso
   no es cosmética: Jev decide sobre ese texto, y con una acción era un dato falso.
5. El dinero se pedía en USDT y el subtítulo decía que las órdenes se ponen en Binance, con Apple
   en pantalla.

**Decisión de producto.** Con acciones, si Alpaca no puede decir si la bolsa está abierta, se
responde **cerrada**. Es el lado que no empuja a operar.

**Tres rondas de revisión.** La tercera no encontró nada a medias, pero sí dos cosas más que se
arreglaron aquí: el guardia de red no cubría `httpx` (por donde saldrá el cliente de OpenRouter en
E4), así que ahora corta también en `socket.getaddrinfo` y vale para cualquier librería; y
`_fecha_y_hora` decidía el "hoy" comparando la fecha de Nueva York con la de UTC, así que cada
tarde anunciaba como "hoy" una apertura que era al día siguiente.

**Lo que se deja anotado y no se toca aquí.** `journal.py` y `jev.py` guardan la hora sin huso, y
la bitácora mezcla la del PC y la del VPS en la misma tabla (es de E6). `pandas>=2.0,<4` sin clavar
siendo la librería de la que depende todo esto: antes del 16 conviene un `requirements.lock` con
`pip freeze`. Y para E5, que `decision.py` conozca el horario de bolsa y que el aviso se repita
junto a los números de COMPRAR, en vez de quedarse arriba de la página con el gráfico en medio.

**Qué decidió Axel.** Mergear el PR #11 y seguir con E3.

**Cómo se probó.** `python -m pytest` → 265 pasaron (85 al cerrar E1), con la red cortada en toda la suite. Contra las APIs reales: las
6 temporalidades de BTCUSDT en Binance y las 6 de AAPL, NVDA y SPY en Alpaca, 36 combinaciones,
todas por debajo de 0,7 s (el criterio del issue pedía menos de 3 s). En el navegador: el gráfico
de cripto y el de acciones, el aviso de la bolsa y el cambio de moneda de la barra lateral.

**Qué encontró el Revisor.** Cuatro cosas, ninguna bloqueante, y la primera es la que importa:
los **tests de acciones salían a internet de verdad**. La fixture solo simulaba Binance, así que
llamaban a Alpaca con las claves del PC de Axel; en la CI, sin claves, pasaban por el camino del
error y daban verde por el motivo equivocado. Se reprodujo espiando `requests.get` antes de
arreglarlo, y ahora hay una prueba que falla si algún test de la app vuelve a tocar la red.
Las otras tres: el símbolo escrito a mano entraba sin validar en la **ruta** de una petición
firmada; cambiar de mercado reiniciaba el capital a 100 y recalculaba en silencio un análisis ya
guardado; y el aviso de capital insuficiente seguía nombrando a Binance con una acción.

**La segunda ronda, y por qué importa.** El Revisor volvió a mirar y dijo que el arreglo de los
tests estaba **a medias**: tapaba el caso, no el agujero. Una prueba suelta solo vigila el camino
que ella misma recorre, aunque se llame "ningún test sale a la red". Quedaba vivo otro test que
monta su propio `AppTest` sin simular nada y que, desde que el gráfico se dibuja en cada rerun,
pedía velas de verdad a Binance.

El corte pasó a una fixture `autouse` en `conftest.py`, para toda la suite. Y hereda de
`BaseException` a propósito: la primera versión lanzaba un error normal, la app lo tragaba con su
`except Exception` para enseñar un mensaje amable, y el test pasaba igual. **El guardia existía y
no guardaba nada.** Se comprobó quitando el mock de Alpaca: ahora salta y dice la URL exacta.

**Una afirmación que escribí sin comprobar, y era falsa.** Al añadir `tzdata` a `requirements.txt`
escribí, en el commit y aquí, que sin esa línea *"en el contenedor Linux habría reventado"*. El
Revisor marcó que eso no estaba verificado. Lo comprobé en el contenedor que está corriendo en el
VPS, que todavía no tiene esa línea: la conversión **funciona** (`13:34 EST`), porque la imagen
`python:3.11-slim` va sobre Debian y trae `/usr/share/zoneinfo`.

Declarar `tzdata` sigue siendo lo correcto —es dejar de depender de que la imagen base traiga algo
que nadie prometió, y pandas solo lo instala en Windows—, pero no arregla ningún fallo, y decir que
sí lo arreglaba era inventarse un mérito. El commit `cd709f2` se quedó con esa frase: esta entrada
la corrige.

El Revisor añadió algo que sí es cierto y no se me había ocurrido: **la CI tampoco protege esa
línea**, porque el Ubuntu de GitHub también trae las zonas del sistema. Si alguien la borra, la CI
sigue verde. Por eso ahora hay un test en `tests/test_despliegue.py` que exige que esté declarada,
y que explica que no vigila un fallo sino una dependencia implícita.

**Lo que el Revisor no pidió y se cambió igual.** El corte de fin de semana del gráfico escondía
también el after-hours del viernes, que en UTC cae en sábado. El commit que lo añadió decía que
tapar una vela real es peor que dejar un hueco, así que ahora el código lo comprueba antes.

**De paso.** El diagrama de `deploy.md` y la plantilla del `secrets.toml` mandaban a
`/opt/trader/secrets.toml`, cuando las instrucciones que se ejecutan usan `/opt/trader/conf/`.
Quien siguiera el diagrama habría dejado el archivo donde el contenedor no lo monta.

---

### 2026-12-10 · E2 · Despliegue en el VPS, y el fallo que solo apareció ahí (#2, PR #11)

| | |
|---|---|
| **Agentes** | DevOps, Implementador, Tester |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Rama / PR** | `fix/2-proveedor-de-login` · PR #11 |

**Qué se pidió.** Axel mergeó el PR #10, preparó el VPS (cliente de OAuth en Google Cloud, `.env`,
`secrets.toml`, llave de despliegue) y pidió terminar el despliegue.

**Qué se hizo.** Se clonó el repo en `/opt/trader/app`, se construyó la imagen, se levantó el
contenedor y, antes de publicar nada, se comprobó la pantalla por un **túnel SSH**, para no exponer
la app a internet mientras se validaba. Con el login funcionando se aplicó el bloque de nginx que
Axel había aprobado, con respaldo previo y `nginx -t` antes de recargar.

**El fallo que ningún test vio.** Con todo desplegado, el botón "Entrar con Google" daba un error
sin explicación. En el log del contenedor:

```
StreamlitAuthError: ... missing the following keys: ['client_id', 'client_secret',
'server_metadata_url']
```

**`st.secrets` no devuelve `dict` sino `AttrDict`**, que es un `Mapping` pero no un `dict`. El
código preguntaba `isinstance(valor, dict)`, no encontraba nunca `[auth.google]`, llamaba a
`st.login()` sin proveedor y Streamlit se ponía a buscar las claves sueltas en `[auth]`.

Lo importante no es el error, sino que **162 tests estaban en verde con el login roto**: los fakes
usaban diccionarios normales, un tipo que en producción no existe. Un test que inventa sus propios
tipos comprueba el invento, no el programa. Ahora los fakes envuelven las secciones en `AttrDict`,
que es exactamente lo que falla si alguien vuelve a preguntar por `dict`.

**Lo que esto cambió, además del arreglo.** `configurado()` ya no se conforma con que exista
`[auth]`: exige que el login se pueda usar de verdad. Una configuración a medias cuenta como "no
configurado", así que con `REQUIRE_LOGIN=1` la app se cierra diciendo qué pasa, en vez de mandarle
al visitante un error que no dice nada.

**Otra comprobación que mentía.** `deploy.md` daba por bueno el despliegue si
`curl /trade | grep "Entrar con Google"` encontraba el texto. Nunca lo encuentra: Streamlit manda un
HTML casi vacío y pinta por WebSocket. Ese `grep` imprimía "PELIGRO" tanto si el login funcionaba
como si no. Es el segundo caso en esta etapa de una comprobación que no distingue el éxito del
fracaso; el primero lo encontró el Revisor en el PR #10.

**Qué hizo Axel.** Creó el cliente de OAuth, escribió el `.env` y el `secrets.toml` en el servidor,
registró la llave de despliegue, mergeó el PR #10 y aprobó el cambio de nginx. Decidió también que
las carpetas del VPS no nombraran las herramientas, antes de desplegar.

**Cómo se probó.** 193 tests. En el servidor: contenedor *healthy*, el puerto 8501 **no** alcanzable
desde fuera (comprobado desde el PC), `/`, `/rifa/` y `/japones/` siguen respondiendo, y
`https://axelicisnero.com/trade` muestra la pantalla de login sin nada de la app detrás. Pulsando el
botón, Google muestra su pantalla de acceso con el `redirect_uri` correcto y el scope
`openid email profile`: el cliente es válido. **La vuelta completa del login (entrar y quedar
dentro) la tiene que probar Axel**, porque hace falta su cuenta.

---

### 2026-12-09 · E2 · Login de Google y contenedor para el VPS (#2)

| | |
|---|---|
| **Agentes** | Implementador, Tester, DevOps |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Rama / PR** | `feat/2-vps-y-login` |

**Qué se pidió.** Axel mergeó el PR #9 y dijo "arranca con E2": publicar la app en
`https://axelicisnero.com/trade` con HTTPS y login de Google solo para los correos autorizados.

**Qué hizo cada agente.**
- *Implementador:* `auth.py` con `st.login()`, la comparación contra `ALLOWED_EMAILS` y las
  pantallas de login y de acceso denegado; `config.get_setting()` para la configuración que no es
  secreta; y la llamada a `sesion_valida()` en `app.py` justo después de `set_page_config`.
- *Tester:* 28 casos nuevos. La lógica de decisión se escribió aparte de Streamlit (`decidir()`)
  para poder probarla de verdad, y el criterio de aceptación del PRD se probó a nivel de pantalla
  con `AppTest`, espiando el mercado, Jev y la bitácora para comprobar que una cuenta ajena no
  dispara **ninguna** llamada.
- *DevOps:* `Dockerfile` (sin root, healthcheck, el puerto solo en 127.0.0.1), `docker-compose.yml`,
  `.dockerignore`, `.streamlit/secrets.toml.example` y `deploy.md`.

**Qué se aceptó.** Todo lo anterior. 146 tests en verde y la revisión de secretos sin hallazgos.

**Qué se corrigió.**
- *Dos suposiciones del PRD se comprobaron en vez de copiarse.* La URI de redirección del login
  venía como "probablemente `/trade/oauth2callback`"; se verificó en el código de Streamlit
  (`create_auth_routes` monta `oauth2callback` bajo el `baseUrlPath`, y `auth_util` exige que la
  URI termine en `/oauth2callback`), así que ahora está confirmada, no supuesta.
- *El proxy no era el que se creía.* El PRD y `deploy.md` hablaban de "Caddy o Nginx". Resolviendo
  el dominio: `axelicisnero.com` → `45.63.106.25`, que es el VPS `axel-vps`, con **nginx 1.24**. El
  de Caddy es otro VPS distinto. Si se hubiera seguido el documento a ciegas, el despliegue se
  habría intentado contra el servidor equivocado.
- *Un test propio estaba mal, no el código.* El primer `stub` de `journal.listar` devolvía `None` y
  rompía la pestaña de operaciones. Se cambió para que registre la llamada y delegue en la función
  real.
- *Decisión de seguridad que no estaba pedida:* si el login está configurado y `ALLOWED_EMAILS`
  queda vacía o mal escrita, **no entra nadie**, ni Axel. Lo contrario —abrirse ante la duda—
  dejaría la app en internet sin puerta. También se exige `email_verified`.

**Qué encontró el Revisor (PR #10).** Tres hallazgos que bloqueaban, los tres aceptados. El
importante: **siguiendo `deploy.md` al pie de la letra, lo más probable era que la app quedara
publicada en internet sin login, y en silencio.**

1. *Fail-open.* `configurado()` se tragaba cualquier excepción y devolvía `False`, y "no hay login"
   valía por "adelante". El camino real: si `/opt/jev-trader/secrets.toml` no existía al primer
   `docker compose up`, Docker creaba un **directorio** con ese nombre, y la app arrancaba abierta
   con la clave de Jev cargada. Lo mismo pasaba si el archivo existía pero el contenedor no podía
   leerlo. Se cerró por tres lados: `REQUIRE_LOGIN=1` en el contenedor, un `except` que solo se
   traga "no existe el archivo", y montar la carpeta en vez del archivo.
2. *Permisos.* La app corre como uid 10001 y las carpetas del host eran del usuario 1000: el login
   no se podía leer (que llevaba al punto 1) y la bitácora no se podía escribir.
3. *Tracebacks al navegador.* `showErrorDetails` venía en `full`, así que un visitante sin sesión
   podía ver una excepción. Lo prohíbe CLAUDE.md.

También señaló algo más fino que ninguno de los dos había visto: la comprobación del despliegue
pedía un `200` en `/trade`, y **un `200` es exactamente lo que devuelve la app abierta**. La
comprobación no distinguía el éxito del fracaso que se quería evitar.

**Un arreglo que se reportó y no existía.** Al corregir el hallazgo 1 se dijo, aquí y en el PR,
que el Dockerfile ya traía `REQUIRE_LOGIN=1` y `--client.showErrorDetails=none`. **Era falso en los
dos casos:** los reemplazos que llevaban barra invertida fallaron en silencio y nunca tocaron el
archivo. El comentario de la cabecera sí se escribió, así que el Dockerfile quedó *documentando una
protección que no tenía*, que es peor que no haberla puesto: el siguiente que lo lea se queda
tranquilo. Lo detectó el propio agente, al revisar el archivo antes de seguir, después de un aviso
automático de que había cambiado en disco; no fue Axel ni el Revisor.

La causa de fondo no fue el reemplazo fallido sino que **nada comprobaba el Dockerfile**: los 162
tests seguían en verde porque ninguno miraba ahí, y el test que sí probaba `REQUIRE_LOGIN` ponía la
variable a mano. Se añadió `tests/test_despliegue.py` (22 casos) que lee los archivos de despliegue
y comprueba que las decisiones de seguridad siguen escritas donde deben, descartando los
comentarios antes de mirar. Se verificó que esos tests fallan de verdad quitando cada línea.

**Qué se rechazó, y por qué.** El rollback de imagen por etiqueta. Es correcto, pero añade una
convención de etiquetado a una semana de la presentación, y el rollback por commit más `rebuild` ya
cubre el caso. Anotado para E7.

**Qué decidió Axel.** Pendiente: el cambio de nginx está escrito y respaldado, pero **sin aplicar**,
esperando su aprobación. El cliente de OAuth en Google Cloud y el `.env` del VPS son suyos: llevan
credenciales que un agente no debe crear ni escribir.

**Cómo se probó.** 184 tests (`python -m pytest`), 38 de ellos escritos a raíz de la revisión, `python tools/revisar_secretos.py` sin hallazgos,
y la app abierta en el navegador en `localhost:8501` para confirmar que en el PC de Axel sigue sin
pedir login y se ve igual que antes. El contenedor **todavía no se ha construido ni desplegado**:
eso ocurre en el VPS, después de la aprobación.

---

### 2026-12-01 · E1b · Proceso multiagente (#1)

| | |
|---|---|
| **Agentes** | Planificador, Arquitecto, Implementador, Tester, DevOps, Revisor |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Rama / PR** | `feat/1-proceso-multiagente` |

**Qué se pidió.** Axel actualizó el PRD con los requisitos del Proyecto Final y pidió hacer la etapa
E1b siguiendo la sección 9, en una rama con PR, sin merge: él lo aprueba.

**Qué hizo cada agente.**
- *Planificador:* creó las etiquetas y los issues #1 a #8 (E1b y E2–E8), cada uno con tareas y
  criterios de aceptación verificables tomados del PRD.
- *Arquitecto:* escribió `docs/specs/outcome.md` con los indicadores medibles y las decisiones que
  no se negocian, y este log.
- *Implementador:* definió los seis agentes en `.claude/agents/` y las tres skills de
  `.claude/skills/`, con las reglas reales del proyecto (secretos, montos, confirmación de órdenes),
  no descripciones genéricas.
- *Tester:* `tests/test_revisar_secretos.py`, 21 casos que comprueban que el detector encuentra
  claves de verdad y no se queja de lo normal.
- *DevOps:* CI en GitHub Actions con dos trabajos, pruebas y revisión de secretos, en cada push y
  cada PR; plantillas de issue y de PR.

**Qué se aceptó tal cual.** La estructura de agentes y el flujo issue → rama → PR → CI → revisión,
tal como los define la sección 9 del PRD.

**Qué se corrigió.** Dos cosas, y la primera la encontró la CI en su primera ejecución:

1. **La CI se puso roja por el propio archivo de pruebas.** `tools/revisar_secretos.py` detectó las
   claves inventadas de `tests/test_revisar_secretos.py` y falló, con razón. En el PC no había
   saltado porque el archivo todavía no estaba registrado en Git y el detector solo mira lo que Git
   conoce. Se añadió la marca `secreto-de-prueba`, que silencia los patrones en esa línea pero
   **no** el valor real de un secreto, y una prueba que comprueba justo esa diferencia. Útil de
   verdad: la CI encontró en Linux algo que la revisión manual en Windows no veía.
2. **El agente afirmó una corrección que nunca ocurrió.** Al redactar esta misma entrada escribió
   que había tenido que excluir el PDF de la guía y el `.drawio` de la arquitectura porque el
   detector los marcaba como sospechosos. Al ir a comprobarlo, resultó falso: la exclusión de
   binarios estaba desde la primera versión y, quitándola, esos archivos tampoco saltan, porque ni
   siquiera se leen como texto. Se reescribió la entrada. Queda anotado porque es justo lo que este
   log tiene que mostrar: algo verosímil afirmado sin verificar, detectado al verificarlo.

**Qué dijo el Revisor.** Veredicto: *aprobable con cambios menores*. Nada del PR ponía en riesgo un
secreto ni tocaba dinero, órdenes o la decisión, pero encontró tres cosas que sí importaban en el
propio detector de secretos, y las tres se arreglaron:

1. **Fallaba hacia verde.** Si Git no respondía (no es un repo, falta `git`, `safe.directory` en un
   contenedor), `archivos()` devolvía una lista vacía y el programa imprimía "sin hallazgos" y
   terminaba en 0. Un control de seguridad que pasa en verde sin haber mirado nada es peor que no
   tenerlo, porque la casilla del PR se marca igual. Ahora falla en rojo a propósito.
2. **Solo miraba lo registrado en Git,** que es la causa de raíz de la CI roja: la skill manda
   correr la revisión *antes* de commitear, justo cuando el archivo nuevo todavía no está
   registrado. El arreglo anterior tapaba el síntoma. Ahora también revisa lo que no tiene
   `git add`.
3. **La marca `secreto-de-prueba` valía en cualquier archivo,** así que un comentario en `app.py`
   podía silenciar un aviso. Ahora solo vale en `tests/`, `docs/` y `.claude/`, y fuera de ahí es un
   hallazgo.

También señaló falsos positivos del patrón de "cadena larga": un sha256 escrito entero (que
`CLAUDE.md` documenta como nombre de la caché), un `--hash=sha256:` de requirements y una URL de
GitHub con el sha de un commit habrían puesto la CI roja sin que hubiera ningún secreto. Se
descartan los hashes por longitud y se exige que la cadena mezcle mayúsculas, minúsculas y dígitos.
Y faltaba detectar JWT, relevante para el login de Google de E2: se agregó.

De sus observaciones no bloqueantes, se aceptaron dos (cada PR corría la CI dos veces: se limita
`push` a `main` y se agrega `concurrency` y `timeout-minutes`; y `outcome.md` daba por hechos
indicadores que todavía no existen, como `MAX_ORDER_USD` o el panel "Cómo se decidió": ahora dicen
en qué etapa llegan). Se descartó una: fijar las acciones de GitHub por SHA en vez de por tag
mayor, que se deja anotado para cuando la CI despliegue en el VPS. Y se mantuvo
`test_el_repo_actual_esta_limpio` pese a que duplica el trabajo del job de la CI, porque es el que
avisa en el PC antes de subir.

**Qué decidió Axel.** Que E1b fuera en rama con PR y que el merge lo hace él; el PR queda esperando
su aprobación.

**Cómo se probó.** `python -m pytest` → 117 pasaron. `python tools/revisar_secretos.py` → sin
hallazgos, 52 archivos revisados. La CI de GitHub Actions corre lo mismo en Linux, y fue ella la que
encontró el problema del punto 1. Cada arreglo pedido por el Revisor lleva su prueba: que falle en
rojo si Git no responde, que revise lo que no está registrado, que la marca fuera de su sitio sea un
hallazgo, y que un sha256 o una URL larga no la disparen.

---

### 2026-12-01 · E1 · Base del repo, adaptadores de mercado y pruebas (#1)

| | |
|---|---|
| **Agentes** | Arquitecto, Implementador, Tester |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Commit** | `e8af2d9` (anterior al flujo de PRs, que empieza en E1b) |

**Qué se pidió.** Empezar por la etapa E1: revisar `.gitignore`, iniciar el repo y hacer el primer
push, partir `market.py` en `markets/` sin cambiar el comportamiento, y escribir las pruebas de
`decision.py`.

**Qué hizo cada agente.**
- *Arquitecto:* definió la interfaz `Market` (`get_candles`, `get_rules`, `get_price`) y dejó las
  seis temporalidades del PRD en `markets/base.py`, para que E3 solo tenga que agregar Alpaca al
  registro de fuentes.
- *Implementador:* movió el código de Binance a `markets/binance.py`, los indicadores a
  `indicators.py` y reconectó `app.py`. En pantalla no cambió nada: siguen las mismas cuatro
  temporalidades.
- *Tester:* 85 pruebas, ninguna con internet ni con llamadas reales.

**Qué se aceptó tal cual.** El reparto `markets/` + `indicators.py` que ya pedía el PRD, y la idea
de dejar las seis temporalidades definidas desde E1 aunque la UI todavía ofrezca cuatro.

**Qué se corrigió.** Tres cosas, y dos las encontraron las propias pruebas:
1. Las velas simuladas de los tests traían la fecha como texto, cuando Binance la manda como número.
   El test fallaba por culpa del test, no del código.
2. `Decimal.normalize()` dejaba las reglas del par como `1E-8` o `1E+1`, y eso se le muestra a Axel
   en pantalla. Se cambió por un formato sin notación exponencial.
3. `fuente("BINANCE")` y `fuente("binance")` devolvían dos objetos distintos, porque la caché
   guardaba el texto sin normalizar.

**Hallazgo de seguridad.** `SECRET_NAMES` en `config.py` no incluía `ALPACA_API_KEY` ni
`ALPACA_API_SECRET`, que ya estaban en el PC desde el 1-12. Si una de ellas hubiera aparecido en un
error en pantalla, `redact()` no la habría tapado. Se corrigió y se agregó una prueba que falla si
se agrega una clave nueva y se olvida declararla.

**Qué decidió Axel.** Empezar por E1 y, al verla cerrada, pasar a E1b.

**Cómo se probó.** `python -m pytest` → 85 pasaron. Datos reales de Binance por el adaptador nuevo
(BTCUSDT 4h, ETHUSDT 1h, SOLUSDT 1d, más 1w y 1M). La app abierta en `localhost:8501` cargando igual
que antes, sin errores. Revisión del `git diff --cached` contra las cuatro claves presentes en el
PC: ninguna aparecía.
