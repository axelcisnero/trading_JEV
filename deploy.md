# Desplegar Jev Trader en el VPS

La app queda publicada en `https://axelicisnero.com/trade`, con login de Google y solo para los
correos autorizados.

Cómo encaja todo:

```
internet → HTTPS → nginx del VPS (/trade) → 127.0.0.1:8501 → contenedor trader
                                                                   ↓
                                        /opt/trader/.env          (claves)
                                        /opt/trader/conf/secrets.toml (login de Google)
                                        /opt/trader/datos         (bitácora y caché)
```

El contenedor **no** está expuesto a internet: escucha en `127.0.0.1:8501` y solo nginx, desde la
propia máquina, llega a él. El HTTPS ya está puesto: Certbot tiene el certificado de
`axelicisnero.com` desde antes.

**El servidor, comprobado el 09-12-2026:** `axelicisnero.com` resuelve a `45.63.106.25`, que es el
VPS `axel-vps` del `.ssh/config`. Usa **nginx 1.24**, no Caddy (el de Caddy es el otro VPS, el de
Tempo Cargo; no confundirlos). Docker 29.5.3 con Compose v5.1.4, 46 GB libres y el puerto 8501
libre. En esa misma máquina corren en producción el agente de Instagram de Hardsoft, el
portafolio, la rifa, el entrenador de japonés y nubecreations: **Jev Trader se cuelga del nginx
que ya está, sin tocar nada de eso**.

---

## Reglas que no se rompen

- **Ningún secreto entra al repo ni a la imagen.** Las claves viven en `/opt/trader/.env`
  (fuera del repo, `chmod 600`) y el login en `/opt/trader/conf/secrets.toml`. Docker los monta.
- **Las claves del VPS son distintas a las del PC de Axel.** Si una se filtra, se revoca una sola.
- **La clave real de Binance existe solo en el VPS**, restringida a su IP y sin permiso de retiro.
- **Antes de tocar el proxy:** respaldar la configuración y que Axel apruebe el cambio.
- **Antes de subir algo:** `python -m pytest` y `python tools/revisar_secretos.py` en verde.

---

## 1. Una sola vez: preparar el VPS

### 1.1 Carpetas

```bash
sudo mkdir -p /opt/trader/datos /opt/trader/conf
sudo chown -R $USER:$USER /opt/trader
chmod 700 /opt/trader
```

La carpeta `datos` es el volumen: ahí quedan la bitácora (`bitacora.db`) y la caché de Jev, y
sobreviven a cada despliegue. En `conf` va el `secrets.toml` del login.

> **Los permisos importan más de lo que parece.** Dentro del contenedor la app corre como el
> usuario `10001`, no como tú. Si las carpetas quedan solo a tu nombre, pasan dos cosas feas: la
> bitácora no se puede escribir, y el login no se puede leer. Por eso, al final de la sección 1,
> los archivos se le pasan a ese usuario.

### 1.2 Las claves

Crear `/opt/trader/.env` con el editor, **sin** pasar los valores por la línea de comandos
(quedarían en el historial del shell):

```bash
nano /opt/trader/.env
chmod 600 /opt/trader/.env
```

Contenido (una por línea, sin comillas y sin espacios alrededor del `=`):

```
JEV_API_KEY=...
ALLOWED_EMAILS=axel.cisnero@gmail.com
```

Opcionales, según lo que ya esté listo: `OPENROUTER_API_KEY`, `LLM_MODEL`,
`BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET`.

`ALLOWED_EMAILS` admite varios correos separados por coma. **Si queda vacía o mal escrita no
entra nadie**, ni Axel: la app se cierra en vez de abrirse.

> Para la presentación conviene agregar el correo del profesor, si lo va a abrir él.

### 1.3 Login de Google

En [Google Cloud Console](https://console.cloud.google.com/apis/credentials) → *Create
credentials* → *OAuth client ID*, tipo **Web application**:

- **Authorized redirect URI:** `https://axelicisnero.com/trade/oauth2callback`

Esa ruta no es una suposición: Streamlit monta `oauth2callback` bajo el `baseUrlPath` de la app
(`streamlit/web/server/starlette/starlette_app.py`), y además exige que `redirect_uri` termine
exactamente en `/oauth2callback`.

Si la pantalla de consentimiento está en modo *Testing*, hay que añadir cada correo como **Test
user** o Google no lo deja entrar. Para la presentación es más seguro ponerla en *Production*
(no hace falta verificación si solo se piden los permisos básicos de perfil y correo).

Después, copiar la plantilla y rellenarla:

```bash
cp .streamlit/secrets.toml.example /opt/trader/conf/secrets.toml
nano /opt/trader/conf/secrets.toml
chmod 600 /opt/trader/conf/secrets.toml
```

El `cookie_secret` es una cadena aleatoria, no un secreto de nadie; se genera así:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 1.4 El código

```bash
cd /opt/trader
git clone https://github.com/axelcisnero/trading_JEV.git app
cd app
```

El repo es privado: hace falta un token o una clave SSH de despliegue (solo lectura).

### 1.5 Permisos (el paso que más fallas causa)

La app dentro del contenedor es el usuario `10001`. Hay que darle lo suyo:

```bash
sudo chown -R 10001:10001 /opt/trader/datos /opt/trader/conf
sudo chmod 700 /opt/trader/datos
sudo chmod 600 /opt/trader/conf/secrets.toml
```

Para leerlos tú después hará falta `sudo`, que es justo lo que se quiere.

---

## 2. Levantar la app

```bash
cd /opt/trader/app
docker compose up -d --build
docker compose ps          # debe decir "healthy" tras unos 30 segundos
docker compose logs -f     # Ctrl+C para salir
```

Comprobación sin pasar por internet, desde el propio VPS:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8501/trade/_stcore/health   # 200
```

Si eso responde 200, la app está bien y lo que falte es cosa del proxy.

---

## 3. El proxy (nginx)

> **Este paso necesita la aprobación de Axel.** El respaldo ya está hecho:
> `/etc/nginx/sites-available/portafolio.bak.pre-trade` (09-12-2026, md5 idéntico al original).

El dominio lo sirve `/etc/nginx/sites-available/portafolio`, activado en `sites-enabled`. Ese
archivo ya publica tres aplicaciones en subrutas (`/`, `/rifa/`, `/japones/`), así que Jev Trader
es una cuarta igual: **el patrón ya está probado en este servidor**.

Si hiciera falta respaldar otra vez:

```bash
sudo cp /etc/nginx/sites-available/portafolio         /etc/nginx/sites-available/portafolio.bak.$(date +%F-%H%M)
```

El cambio es añadir esto **dentro** del `server { ... }` que tiene el `listen 443 ssl`, justo
después del bloque de `/japones`:

```nginx
    # Jev Trader — contenedor trader en 127.0.0.1:8501
    location /trade/ {
        proxy_pass http://127.0.0.1:8501/trade/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Streamlit habla por WebSocket: sin estas dos se queda en "Please wait..." para siempre.
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_read_timeout 3600s;   # la sesión de Streamlit es larga
        proxy_buffering off;

        # La captura del gráfico pasa por aquí. Sin esto, nginx corta en 1 MB con un 413
        # que en el PC no se ve, porque ahí no hay nginx.
        client_max_body_size 10m;
    }

    location = /trade {
        return 301 /trade/;
    }
```

Las cabeceras son las mismas que ya usan `/rifa/` y `/japones/`; lo único propio de Streamlit es
el `proxy_read_timeout` largo y el `proxy_buffering off`.

Nada de lo que ya funciona se toca: no se cambia `location /`, ni el certificado, ni los otros
bloques, ni el nginx de los demás dominios.

```bash
sudo nginx -t                  # tiene que decir "syntax is ok" y "test is successful"
sudo systemctl reload nginx    # reload, no restart: no corta las conexiones vivas
```

`reload` recarga la configuración sin tirar el servicio, así que el portafolio, la rifa y el
japonés siguen atendiendo durante el cambio.

### Comprobar

```bash
# ¿Sigue vivo lo demás? Ninguno debe cambiar por culpa de /trade.
for ruta in / /rifa/ /japones/ /trade/; do
  echo "$ruta -> $(curl -s -o /dev/null -w '%{http_code}' https://axelicisnero.com$ruta)"
done

# ¿El contenedor tiene lo que necesita para exigir login? No imprime ningún valor.
cd /opt/trader/app
docker compose exec -T trader test -r /app/.streamlit/secrets.toml && echo "login: se lee"
docker compose exec -T trader sh -c 'env | grep "^REQUIRE_LOGIN="'
```

> **Nada de lo anterior demuestra que haya puerta, y conviene saberlo.** Streamlit manda un HTML
> casi vacío y pinta la pantalla después, por WebSocket. Un `curl` no va a ver nunca el texto del
> login, funcione o no funcione: buscarlo con `grep` daba una alarma falsa cada vez.
>
> **La comprobación de verdad es abrir `https://axelicisnero.com/trade` en el navegador**, en una
> ventana de incógnito, y ver que sale "Entrar con Google" y no la aplicación. Si además pulsas el
> botón, Google debe mostrar su pantalla de acceso; si responde `redirect_uri_mismatch` o
> `invalid_client`, lo que está mal es el `secrets.toml` o el cliente de Google Cloud, no el proxy.

Y en el navegador, `https://axelicisnero.com/trade`: debe salir la pantalla de login con el botón
**Entrar con Google**, con candado y sin avisos.

### Si algo sale mal

```bash
sudo cp /etc/nginx/sites-available/portafolio.bak.pre-trade         /etc/nginx/sites-available/portafolio
sudo nginx -t && sudo systemctl reload nginx
```

---

## 4. Publicar una versión nueva

```bash
cd /opt/trader/app
git pull
docker compose up -d --build
docker compose ps
```

La bitácora y la caché no se tocan: viven en el volumen, no en la imagen.

### Volver atrás

```bash
cd /opt/trader/app
git log --oneline -5
git checkout <commit-que-funcionaba>     # deja el repo en "HEAD desprendido": es normal aquí
docker compose up -d --build
```

Para volver a la última versión cuando esté arreglada:

```bash
git checkout main && git pull
docker compose up -d --build
```

Mientras el repo esté en HEAD desprendido, `git pull` no sirve: hay que volver a `main` primero.

Y si el problema es el proxy, restaurar el respaldo de la sección 3 y recargar.

---

## 5. Cuando algo no funciona

| Lo que se ve | Qué suele ser |
|---|---|
| "Please wait..." para siempre | nginx no pasa WebSockets. Faltan `Upgrade`/`Connection` en el `location /trade/`. |
| 404 en `/trade` | Falta el `location`/`handle`, o la app no arrancó con `--server.baseUrlPath=trade`. |
| 502 Bad Gateway | El contenedor está caído: `docker compose ps` y `docker compose logs`. |
| `redirect_uri_mismatch` de Google | La URI del Cloud Console no es idéntica a la de `secrets.toml`. |
| "Acceso denegado" con la cuenta de Axel | `ALLOWED_EMAILS` no tiene ese correo, o el `.env` no se recargó: `docker compose up -d`. |
| Pide login en el PC de Axel | Apareció un `.streamlit/secrets.toml` local. Ahí no debe existir. |
| "Esta instalación exige login y no encuentro la configuración" | El contenedor no puede leer `conf/secrets.toml`: no existe, le falta la sección `[auth]` o es de otro usuario. Sección 1.5. **La app no se abre sin puerta: esto es lo correcto.** |
| "unable to open database file" al abrir Mis operaciones | `/opt/trader/datos` no es del usuario `10001`. Sección 1.5. |
| "Acceso denegado" con un correo que sí está en la lista | Google no mandó `email_verified`. Se exige a propósito. Revisar la pantalla de consentimiento. |
| 413 al subir la captura del gráfico | Falta `client_max_body_size` en el `location /trade/`. |
| La bitácora aparece vacía | El volumen no está montado. Revisar `volumes:` en `docker-compose.yml`. |

Ver qué está pasando dentro:

```bash
docker compose logs --tail=100
docker compose exec trader env | grep -c JEV_API_KEY   # 1 = la clave llegó (no imprime el valor)
```

> Nunca hacer `docker compose exec trader env` sin filtrar: imprimiría las claves en pantalla.
