# UrraHosting Minecraft Template

Plantilla Docker Compose para desplegar instancias aisladas de Minecraft
(Vanilla/Paper/Purpur/jar propio) con un panel web de administracion.
Cada copia desplegada se configura solo con un archivo `.env` y queda
completamente aislada de cualquier otra copia: red Docker propia, nombres
de contenedor propios, credenciales propias, directorio de datos propio.

## Arquitectura

```
                 red publica (mc_<INSTANCE_ID>_public)
                          |            |
                    [minecraft]   [dashboard]
                          |            |
                 red interna (mc_<INSTANCE_ID>_internal)
                          |            |
                          |      [docker-proxy]
                          |            |
                     (RCON, sin       (Docker API de solo
                      puerto           esta instancia,
                      publicado)       ACL minima)
```

- **minecraft**: corre el servidor Java. Publica `SERVER_PORT` (TCP/UDP).
  RCON escucha solo en la red interna, nunca se publica al host.
- **docker-proxy** ([tecnativa/docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy)):
  unico componente con acceso a `/var/run/docker.sock`, con una ACL minima
  (estado/arranque/parada/reinicio del contenedor `minecraft`, nada mas).
  El dashboard nunca monta el socket directamente.
- **dashboard**: panel Flask. Habla con `minecraft` por RCON directo (TCP,
  red interna) y con Docker via `docker-proxy`. Publica `DASHBOARD_PORT`.

Todas las variables de entorno de la instancia se pasan explicitamente por
interpolacion de Compose (ver el ancla `x-instance-env` en
`docker-compose.yml`), no via `env_file:` — asi `docker compose --env-file`
funciona correctamente para levantar una segunda instancia desde el mismo
checkout sin heredar secretos de la primera.

## Dominios y Traefik

El subdominio del panel se asigna de forma determinista desde el `.env`:
`https://${INSTANCE_ID}.${PUBLIC_BASE_DOMAIN}/dashboard`. Por ejemplo, si el
identificador es `jkehgkjeghjkajkl`, el panel queda en
`https://jkehgkjeghjkajkl.urrahosting.cl/dashboard`. Solo hay que configurar
un registro DNS wildcard `*.urrahosting.cl` hacia Traefik.

Para habilitar los labels de Traefik usa el overlay incluido:

```bash
docker compose -f docker-compose.yml -f docker-compose.traefik.yml up -d
```

El nombre base del servidor Minecraft puede ser el mismo subdominio, pero
Minecraft es TCP y su protocolo no permite que Traefik seleccione una
instancia por hostname. Cada servidor necesita un **entrypoint/puerto TCP
dedicado** en Traefik (por ejemplo `minecraft-25565` escuchando en `:25565`),
declarado como `TRAEFIK_MINECRAFT_ENTRYPOINT` en el `.env`. Para conectar sin
escribir el puerto, publica un registro DNS SRV `_minecraft._tcp.<subdominio>`
que apunte a ese puerto. No uses varios routers `HostSNI(*)` en el mismo
entrypoint: el primero capturaria todo el trafico.

## Inicio rapido: crear una instancia

1. Copia `.env.example` a `.env`.
2. Genera un `INSTANCE_ID` unico:
   ```bash
   python3 -c "import uuid; print(uuid.uuid4())"
   ```
3. Genera secretos unicos (nunca reutilices los del ejemplo):
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(18))"   # RCON_PASSWORD / APP_PASSWORD
   python3 -c "import secrets; print(secrets.token_hex(32))"       # APP_SECRET
   ```
4. Completa `SERVER_PORT`, `DASHBOARD_PORT` y `DATA_DIR` (por ejemplo
   `./instances/<INSTANCE_ID>`) con valores que no colisionen con otra
   instancia que ya tengas corriendo en el mismo host.
5. Deja `SERVER_TYPE=custom` sin jar todavia, o instala una distribucion
   desde el panel despues del primer arranque (ver mas abajo). Si vas a
   subir tu propio jar, colocalo en `${DATA_DIR}/server/` con el nombre
   indicado en `SERVER_JAR` antes de arrancar.
6. Levanta la instancia:
   ```bash
   docker compose up -d
   ```
7. Entra al panel en `http://localhost:<DASHBOARD_PORT>` con `APP_USER` /
   `APP_PASSWORD`. Esas credenciales crean el administrador inicial; desde la
   seccion **Usuarios** del panel podras anadir administradores u operadores.

El validador (`config/instance_config.py`) revisa todo el contrato antes de
arrancar: UUID valido, puertos, rutas, tipos, y rechaza secretos debiles o
por defecto conocidos (`admin`, `password123`, los del propio `.env.example`,
etc.). Si algo es invalido, el contenedor `minecraft` sale con un mensaje
claro en los logs y nunca imprime el valor de un secreto, solo que clave
fallo.

## Estructura de datos por instancia

```
${DATA_DIR}/
  server/     jar activo, mundo, server.properties, installation.json
  plugins/    plugins Bukkit/Spigot/Paper/Purpur
  mods/       mods de Fabric, Forge y NeoForge
  uploads/    area temporal del gestor de archivos
  backups/    reservado, sin automatizacion de backups todavia (ver Limitaciones)
  panel/      usuarios y datos privados del panel
```

Ninguna de estas rutas vive dentro del repositorio: `${DATA_DIR}` es la
unica raiz que se monta en los contenedores. El repositorio en si nunca se
monta completo (a diferencia de la version anterior de este proyecto).

## Software desde el panel

La seccion **Software** permite buscar versiones despues de elegir Vanilla,
Paper, Purpur, Fabric, Forge o NeoForge. Spigot y Bukkit tambien se instalan
desde el panel mediante el BuildTools oficial; esa compilacion puede tardar
varios minutos. Forge y NeoForge ejecutan sus instaladores oficiales y usan
el lanzador generado por estos al iniciar el contenedor.

## Multiples instancias en el mismo host

Dos formas soportadas, ambas aisladas correctamente:

- **Copias de directorio** (recomendado, mas dificil de confundir a mano):
  clona/copia todo el repo por instancia, cada copia con su propio `.env`.
- **Un solo checkout + `--env-file`**: mantiene un `.env` por instancia
  (ej. `.env.instancia-a`, `.env.instancia-b`) y levanta cada una con
  `docker compose --env-file .env.instancia-a up -d`. Como todas las
  variables pasan por interpolacion, cada instancia obtiene sus propios
  nombres de contenedor, redes, puertos y secretos sin cruzarse.

En ambos casos: usa un `INSTANCE_ID`, `SERVER_PORT`, `DASHBOARD_PORT` y
`DATA_DIR` distintos por instancia. Verificado en la practica: con dos
instancias corriendo simultaneamente, el contenedor del dashboard de una no
puede alcanzar el puerto RCON de la otra ni siquiera por IP directa (las
redes Docker `mc_<INSTANCE_ID>_internal` estan genuinamente separadas).

## Panel de administracion

- **Resumen**: estado del contenedor, jugadores, uptime, distribucion,
  version, Java, jar activo, limites de CPU/RAM, uso de almacenamiento.
- **Consola**: logs en vivo (SSE) con busqueda/filtrado, copiar al
  portapapeles, autoscroll opcional, y envio de comandos RCON.
- **Archivos**: navega `server/plugins/mods/uploads/backups`, sube
  (drag-and-drop o selector, con barra de progreso), descarga y elimina
  archivos. Bloquea traversal de rutas y symlinks; aplica la cuota logica
  de `SERVER_STORAGE_LIMIT_GB`.
- **Software**: instala Vanilla/Paper/Purpur desde sus APIs oficiales
  (descarga con timeout y tamano maximo, verifica el checksum que publique
  cada proveedor, reemplazo atomico del jar). Spigot/Bukkit y otros jars
  no tienen instalacion automatica — usa Archivos para subirlos a mano
  (ver Limitaciones).
- **Configuracion**: vista de solo lectura de los valores efectivos de
  `.env` (nunca muestra contraseñas/secretos).
- **Actividad**: auditoria de acciones (login, comandos RCON, subir/borrar
  archivos, instalaciones), guardada en `${DATA_DIR}/server/activity.log`.

## Matriz de Java

`JAVA_VERSION=auto` resuelve el runtime segun `MINECRAFT_VERSION`:

| Minecraft | Java |
| --- | --- |
| hasta 1.16.5 | 8 |
| 1.17.x | 16 |
| 1.18 - 1.20.4 | 17 |
| 1.20.5 en adelante | 21 |

La imagen tambien incluye Java 25 para distribuciones muy recientes que ya
lo requieran (confirmado en pruebas reales con un build que declaraba
class file version 69). Si necesitas forzar una version fuera de lo que
"auto" elegiria, `JAVA_VERSION=8|16|17|21|25` se respeta con una
advertencia en los logs en vez de bloquear el arranque.

## RCON desde la terminal del host

```bash
./mc-cmd.sh list
./mc-cmd.sh "say hola"
```

Internamente usa `docker compose exec minecraft /minecraft/server/rcon-wrapper.sh <comando>`.
RCON nunca esta expuesto fuera de la red interna de la instancia.

## Backup y recuperacion (manual por ahora)

No hay automatizacion de backups todavia (ver Limitaciones). El
procedimiento manual:

1. `docker compose stop minecraft` (o boton "Parar" en el panel) para
   asegurar un guardado limpio del mundo antes de copiar.
2. Copia `${DATA_DIR}` completo a donde guardes tus backups.
3. Para restaurar: reemplaza `${DATA_DIR}` con la copia y
   `docker compose up -d`.

Para revertir una instalacion de software: no hay rollback automatico. Si
vas a probar una distribucion nueva, copia manualmente
`${DATA_DIR}/server/<tu-jar-actual>.jar` a `${DATA_DIR}/backups/` antes de
instalar, para poder volver a subirlo por Archivos si algo sale mal.

## Migrar una instancia existente (single-instance -> plantilla)

Si vienes de un despliegue anterior con `data/`, `plugins/`, `server.jar`
en la raiz del repo (el formato viejo de este proyecto):

1. Genera un `INSTANCE_ID` y define `DATA_DIR=./instances/<INSTANCE_ID>`.
2. Mueve `data/*` a `${DATA_DIR}/server/`, `plugins/*` a
   `${DATA_DIR}/plugins/`, y `server.jar` a `${DATA_DIR}/server/server.jar`
   (o el nombre que pongas en `SERVER_JAR`).
3. Rellena el resto del contrato en `.env` (ver `.env.example`). Genera
   secretos nuevos: no reutilices contraseñas que hayan estado en un
   `.env` viejo sin `.gitignore`, aunque nunca se hayan commiteado.
4. Arranca y revisa los logs: si el jar requiere un Java distinto al que
   "auto" hubiera elegido, el arranque falla con un mensaje claro
   indicando que Java realmente necesita (ajusta `JAVA_VERSION`).

## Modelo de seguridad (resumen)

- RCON nunca tiene `ports:` en Compose; solo alcanzable desde la red
  interna de la propia instancia.
- El dashboard nunca monta `/var/run/docker.sock`; habla con Docker via
  `docker-proxy`, con ACL reducida a estado/arranque/parada/reinicio del
  contenedor de esta instancia (verificado tambien por su label
  `com.urrahosting.instance` en cada llamada).
- CSRF (Flask-WTF) en toda ruta que cambia estado; rate limit en login
  (5/min); comparacion de credenciales en tiempo constante
  (`secrets.compare_digest`).
- Gestor de archivos: resuelve y valida cada ruta contra su raiz permitida,
  nunca sigue ni sobrescribe symlinks, subidas atomicas (archivo temporal +
  `os.replace`).
- Ambos contenedores corren como usuario no-root.
- Ningun secreto (contraseñas RCON/panel, `APP_SECRET`) se imprime en logs
  en ningun punto del entrypoint ni del dashboard.

## Limitaciones conocidas / trabajo futuro

- **Sin backups automaticos** ni historial/rollback de instalaciones mas
  alla del ultimo `installation.json`. Ver la seccion de Backup arriba
  para el procedimiento manual.
- **Spigot/Bukkit y Fabric/Forge/NeoForge** no tienen instalacion
  automatica: Spigot/Bukkit por los terminos ambiguos de redistribucion de
  BuildTools, y los modded loaders por requerir instaladores propios. Usa
  `SERVER_TYPE=custom` y sube el jar por Archivos.
- **Sin TLS/reverse proxy incluido.** Si vas a exponer el dashboard fuera
  del host, pon un reverse proxy (Caddy/Traefik/nginx) delante con TLS;
  este repo no lo trae por defecto.
- **Cuota logica, no de filesystem.** `SERVER_STORAGE_LIMIT_GB` se aplica
  a nivel de aplicacion (suma de tamanos antes de escribir); no es una
  cuota rigida del sistema de archivos. Si necesitas una garantia dura,
  monta `DATA_DIR` sobre un volumen/filesystem con cuota real del host.

## Desarrollo y pruebas

```bash
python -m pytest tests/ -v      # suite unitaria (config, storage, RCON, catalogo, instalador)
docker compose config -q        # valida el compose sin construir nada
```
