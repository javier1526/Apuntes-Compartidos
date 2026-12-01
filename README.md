# Apuntes Compartidos

Aplicación académica para organizar apuntes privados en texto plano y compartirlos con otros estudiantes. El propietario puede conceder acceso individual de lectura y revocarlo de inmediato, incluso si el destinatario conserva un JWT válido. La interfaz permite buscar por título o asignatura, gestionar apuntes propios y leer los recibidos.

El proyecto usa Python 3.11.9, Django 5.2 LTS, Django REST Framework, Simple JWT, Django Guardian, django-allauth con Google OAuth y SQLite para desarrollo. La interfaz usa plantillas Django, Bootstrap 5.3, JavaScript nativo y Fetch. Bootstrap e Inter se sirven localmente e incluyen sus licencias.

- [Aplicación en Render](https://apuntes-compartidos.onrender.com/)
- [Repositorio en GitHub](https://github.com/javier1526/Apuntes-Compartidos)

## Instalación local en Windows

En PowerShell, desde la raíz del proyecto, crea el entorno si aún no existe e instala las versiones fijadas en `requirements.txt`.

```powershell
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    py -3.11 -m venv .venv
}
$pythonVenv = '.\.venv\Scripts\python.exe'
& $pythonVenv --version
& $pythonVenv -m pip install -r requirements.txt
```

Crea `.env` a partir de `.env.example` solo la primera vez. El siguiente bloque conserva un archivo existente y genera una clave local sin mostrarla.

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    $claveLocal = & $pythonVenv -c 'import secrets; print(secrets.token_urlsafe(48))'
    if ($LASTEXITCODE -ne 0 -or -not $claveLocal) {
        throw 'No se pudo generar DJANGO_SECRET_KEY.'
    }
    $lineas = (Get-Content -LiteralPath .env.example) -replace '^DJANGO_SECRET_KEY=.*$', "DJANGO_SECRET_KEY=$claveLocal"
    New-Item -Path .env -ItemType File -Value ($lineas -join [Environment]::NewLine) -ErrorAction Stop | Out-Null
    Remove-Variable claveLocal,lineas
}
```

| Variable | Uso local |
|---|---|
| `DJANGO_SECRET_KEY` | Clave privada generada para la instalación. |
| `DJANGO_DEBUG` | `True` para desarrollo según la plantilla. El valor predeterminado es `False`. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` para las URLs locales. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Opcionales para acceso local con contraseña. Completa ambas para habilitar Google. |

Aplica las migraciones, crea un superusuario interactivo y arranca Django. Ejecuta `createsuperuser` solo si necesitas crear esa cuenta.

```powershell
& $pythonVenv manage.py migrate
& $pythonVenv manage.py createsuperuser
& $pythonVenv manage.py runserver 127.0.0.1:8000
```

- Acceso web: [127.0.0.1:8000/iniciar-sesion/](http://127.0.0.1:8000/iniciar-sesion/).
- Administración: [127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).
- Base de la API: [127.0.0.1:8000](http://127.0.0.1:8000), con las rutas de la tabla siguiente.

### Cuentas para la demostración

En Django Admin, entra a **Usuarios → Añadir usuario** y crea dos cuentas locales activas con contraseña, `demo_ana` (A, propietaria) y `demo_berta` (B, destinataria). Para usar el entorno de ejemplo, el correo de B debe ser `berta@example.com`. Puedes crear una tercera cuenta local con otro correo para comprobar que una persona ajena sigue sin acceso después de compartir con B. Usa cuentas y apuntes descartables para la demostración.

Elige contraseñas distintas y guárdalas fuera del código. Puedes generar una por cuenta en una consola privada con `& $pythonVenv -c 'import secrets; print(secrets.token_urlsafe(24))'`. Las cuentas locales obtienen JWT directamente mediante la API. Una cuenta creada por Google utiliza el flujo web y el puente de sesión.

## Google OAuth en local

1. Crea o selecciona un proyecto en [Google Cloud Console](https://console.cloud.google.com/).
2. En **Google Auth Platform**, configura la pantalla de consentimiento, la audiencia y los datos de contacto. Si corresponde, agrega tus cuentas de prueba en **Audience → Test users**. Los alcances son `openid`, `profile` y `email`. [Guía de consentimiento de Google](https://developers.google.com/workspace/guides/configure-oauth-consent)
3. En **Clients**, crea un cliente OAuth de tipo **aplicación web** y registra exactamente `http://127.0.0.1:8000/accounts/google/login/callback/`. Usa ese mismo host y puerto al abrir la aplicación. [Guía OAuth para aplicaciones web](https://developers.google.com/identity/protocols/oauth2/web-server)
4. Guarda el ID y el secreto en `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` de tu `.env` local, y reinicia Django. El cliente se configura desde el entorno.
5. Pulsa **Continuar con Google**. Comprueba que llegas a **Mis apuntes** y que puedes crear un apunte. Cierra sesión, entra con la misma identidad y verifica que se reutiliza la cuenta y que el apunte sigue disponible.

El alta requiere un correo verificado. Django Admin y Google comparan correos sin distinguir mayúsculas y descartando espacios externos. Un correo duplicado se rechaza y la coincidencia con una cuenta local no inicia sesión ni vincula las cuentas. El retorno de Google reutiliza la identidad mediante el identificador del proveedor.

Se confirmó el inicio de sesión real con Google tanto en local como en producción. Las pruebas automatizadas de Django simulan las respuestas del proveedor.

## Uso de la interfaz

La ruta `/` redirige a **Iniciar sesión** (`/iniciar-sesion/`) si no hay una sesión activa y a **Mis apuntes** (`/cuenta/`) si la hay. En producción se comprobó que el acceso anónimo a la raíz devuelve HTTP 302 hacia el inicio de sesión. Las dos redirecciones están cubiertas por pruebas de Django.

En **Mis apuntes**, busca por título o asignatura. Usa **Nuevo apunte** para guardar título, asignatura y contenido. Abre una tarjeta para consultar las fechas y leer el texto completo. Desde un apunte propio puedes **Editar**, **Compartir y gestionar accesos** por correo, revocar un acceso o **Eliminar** tras confirmar.

En **Compartidos conmigo**, busca y lee los apuntes recibidos. La barra lateral de escritorio y el menú de móvil permiten cambiar de sección y **Cerrar sesión**. El navegador usa el puente de sesión con CSRF, conserva el access token en memoria y, si recibe 401, obtiene otro token y reintenta una vez. Si la sesión terminó, vuelve al inicio de sesión.

## API REST

Envía `Content-Type: application/json` para cuerpos JSON y `Authorization: Bearer <access>` a las rutas de apuntes. El `access` autoriza durante cinco minutos. El `refresh` de la API REST permite obtener un access nuevo durante su vigencia (un día con la configuración actual) mediante la ruta de renovación. El puente web devuelve exclusivamente `access`.

| Método | Ruta | Finalidad | Autenticación | Permiso | Éxito |
|---|---|---|---|---|---|
| POST | `/api/token/` | Obtener access y refresh | Usuario y contraseña | Cuenta activa | 200 |
| POST | `/api/token/refresh/` | Renovar access | Refresh en JSON | Refresh válido y cuenta activa | 200 |
| POST | `/api/auth/sesion/` | Obtener access desde el navegador | Sesión Django y CSRF | Cuenta activa | 200 |
| GET | `/api/apuntes/` | Listar y buscar | Bearer | `view_apunte` individual para cada apunte | 200 |
| POST | `/api/apuntes/` | Crear | Bearer | Cuenta activa. Se asignan los permisos individuales al dueño. | 201 |
| GET | `/api/apuntes/{id}/` | Consultar | Bearer | `view_apunte` individual | 200 |
| PUT | `/api/apuntes/{id}/` | Reemplazar campos editables | Bearer | Dueño con `view_apunte` y `change_apunte` | 200 |
| PATCH | `/api/apuntes/{id}/` | Editar parcialmente | Bearer | Dueño con `view_apunte` y `change_apunte` | 200 |
| DELETE | `/api/apuntes/{id}/` | Eliminar apunte y sus permisos | Bearer | Dueño con `view_apunte` y `delete_apunte` | 204 |
| POST | `/api/apuntes/{id}/compartir/` | Conceder lectura | Bearer | Dueño con `view_apunte` | 200 |
| GET | `/api/apuntes/{id}/compartidos/` | Listar destinatarios | Bearer | Dueño con `view_apunte` | 200 |
| POST | `/api/apuntes/{id}/revocar/` | Revocar lectura | Bearer | Dueño con `view_apunte` | 200 |

**Filtros.** `tipo=propios` es el valor predeterminado. `tipo=compartidos` devuelve los apuntes recibidos. Por ejemplo, `GET /api/apuntes/?tipo=compartidos&search=matrices` busca en título o asignatura. La lista se ordena por última modificación descendente y luego por ID.

**Campos.** `titulo` admite 150 caracteres, `asignatura` 100 y `contenido` 20.000. Los tres son obligatorios para POST y PUT. PATCH acepta los campos que se quieren cambiar. El servidor asigna `id`, `propietario`, `fecha_creacion` y `fecha_modificacion`, y calcula `es_propietario`. Los valores recibidos para esos campos se ignoran.

**Autorización.** Guardian exige permisos individuales sobre el objeto. Los permisos grupales, globales y la condición de superusuario no amplían el acceso. Compartir concede solo lectura a una cuenta activa identificada por un correo único. Compartir dos veces conserva un único permiso. Revocar actúa sobre los destinatarios actuales e incluye a quienes fueron desactivados. Si dos destinatarios llegan a tener el mismo correo, el dueño debe resolver la ambigüedad antes de revocar por esa dirección.

### Ejemplos JSON

Los valores entre `< >` son marcadores de posición. El ID `42` es ilustrativo. Usa el ID de tu respuesta al crear.

| Solicitud | JSON enviado | Respuesta |
|---|---|---|
| `POST /api/token/` | `{"username":"demo_ana","password":"<clave-local-de-A>"}` | 200 `{"access":"<access-de-A>","refresh":"<refresh-de-A>"}` |
| `POST /api/token/refresh/` | `{"refresh":"<refresh-de-A>"}` | 200 `{"access":"<nuevo-access-de-A>"}` |
| `POST /api/auth/sesion/` | Sin cuerpo. Cookie de sesión y `X-CSRFToken` obtenido del formulario de la página | 200 `{"access":"<access-de-la-sesion>"}` |
| `POST /api/apuntes/` | `{"titulo":"Matrices y determinantes","asignatura":"Álgebra lineal","contenido":"Repasar el determinante."}` | 201 con el apunte completo |
| `GET /api/apuntes/?tipo=propios` | Sin cuerpo | 200 con una lista de apuntes completos, o `[]` |
| `GET /api/apuntes/42/` | Sin cuerpo | 200 con el apunte completo |
| `PUT /api/apuntes/42/` | `{"titulo":"Matrices de transición","asignatura":"Álgebra lineal","contenido":"Ejercicios de cambio de base."}` | 200 con el apunte actualizado completo |
| `PATCH /api/apuntes/42/` | `{"contenido":"Resolver el ejercicio 3."}` | 200 con el apunte actualizado completo |
| `DELETE /api/apuntes/42/` | Sin cuerpo | 204 sin cuerpo |
| `POST /api/apuntes/42/compartir/` | `{"correo":" BERTA@example.com "}` | 200 `{"correo":"berta@example.com"}` |
| `GET /api/apuntes/42/compartidos/` | Sin cuerpo | 200 `["berta@example.com"]` |
| `POST /api/apuntes/42/revocar/` | `{"correo":"berta@example.com"}` | 200 `{"correo":"berta@example.com"}` |

Ejemplo de apunte completo devuelto al crear. Al leerlo desde una cuenta destinataria, el mismo objeto muestra `"es_propietario": false`.

```json
{
  "id": 42,
  "titulo": "Matrices y determinantes",
  "asignatura": "Álgebra lineal",
  "contenido": "Repasar el determinante.",
  "propietario": 5,
  "fecha_creacion": "2026-12-01T10:00:00-03:00",
  "fecha_modificacion": "2026-12-01T10:00:00-03:00",
  "es_propietario": true
}
```

| Código | Ejemplo | JSON |
|---|---|---|
| 400 | Título en blanco | `{"titulo":["Este campo no puede estar en blanco."]}` |
| 400 | `tipo=todos` | `{"tipo":"Usa «propios» o «compartidos»."}` |
| 400 | Correo inexistente, inactivo o ambiguo al compartir | `{"correo":"No se pudo identificar un destinatario válido."}` |
| 401 | Apuntes sin JWT | `{"detail":"Las credenciales de autenticación no se proveyeron."}` |
| 403 | Destinatario intenta editar o administrar un apunte compartido | `{"detail":"Usted no tiene permiso para realizar esta acción."}` |
| 403 | Puente sin sesión o sin CSRF válido | Error JSON con `detail` |
| 404 | Apunte inexistente o ajeno sin permiso de lectura | `{"detail":"No Apunte matches the given query."}` |

Los mensajes pueden variar con el idioma o con el motivo del rechazo. Para automatizar, comprueba el código HTTP y, cuando corresponda, la clave del campo o de error.

## Colección Bruno

Abre `bruno/` con **Open Collection** y selecciona el entorno correspondiente.

| Entorno | `base_url` | Credenciales de demostración |
|---|---|---|
| **Local** | `http://127.0.0.1:8000` | Cuentas de la base SQLite local. |
| **Render** | `https://apuntes-compartidos.onrender.com` | Cuentas de PostgreSQL en producción. |

Ambos entornos usan `usuario_a=demo_ana`, `usuario_b=demo_berta` y `correo_b=berta@example.com`. En **Secrets** de cada entorno, introduce las contraseñas correspondientes en `clave_a` y `clave_b`. Los archivos versionados declaran únicamente los nombres de los secretos. [Variables secretas en Bruno](https://docs.usebruno.com/secrets-management/secret-variables)

Ejecuta las 29 solicitudes en orden en el Runner. Los scripts guardan temporalmente los JWT y los identificadores de los apuntes creados. Si cambias de entorno o vence un token, vuelve a autenticar las cuentas antes de volver a ejecutar el recorrido. En la comprobación de revocación se usa el mismo access token de B.

### Recorrido de demostración

Ejecuta `01-obtener-a` y `02-obtener-b` en **Autenticación**. Los otros cuatro casos de esa carpeta prueban renovación, credenciales incorrectas, ausencia de JWT y Bearer inválido. Luego ejecuta **Demostración de permisos** en orden.

| Paso | Acción | HTTP |
|---:|---|---:|
| 1 | A obtiene JWT | 200 |
| 2 | B obtiene JWT | 200 |
| 3 | A crea el apunte y se captura su ID | 201 |
| 4 | A consulta el apunte | 200 |
| 5 | B intenta consultarlo antes de compartir | 404 |
| 6 | A comparte con B | 200 |
| 7 | B consulta el apunte | 200 |
| 8 | B lo encuentra en sus compartidos | 200 |
| 9 | B intenta editarlo | 403 |
| 10 | B intenta eliminarlo | 403 |
| Adicional | B intenta redistribuirlo | 403 |
| 11 | A consulta los destinatarios | 200 |
| 12 | A revoca el acceso de B | 200 |
| 13 | B pierde acceso con el mismo JWT | 404 |
| 14 | A elimina el apunte | 204 |

**CRUD y filtros** usa su propio apunte temporal. Incluye POST, listado de propios, PUT, PATCH, búsquedas positivas y vacía, errores 400 y DELETE final. Si interrumpes la demostración, puedes borrar los apuntes de prueba desde la interfaz del propietario antes de repetirla.

## Despliegue en Render

La aplicación se desplegó correctamente en Render con Django y Gunicorn. Se comprobó el uso de PostgreSQL en producción al crear e iniciar sesión con las cuentas de demostración y al ejecutar el recorrido de apuntes por HTTPS.

El desarrollo local usa Python 3.11.9, SQLite y HTTP. Para Render, el proyecto fija Python 3.11.18 en `.python-version` y usa PostgreSQL y HTTPS, con `DEBUG=False`. Si se configura `PYTHON_VERSION` en el panel, debe ser `3.11.18` para respetar la versión del proyecto. [Versiones de Python en Render](https://render.com/docs/python-version)

Las dependencias añadidas son `psycopg2-binary==2.9.13` (controlador PostgreSQL), `dj-database-url==3.1.2` (configuración de conexiones), `whitenoise==6.12.0` (estáticos) y `gunicorn==27.0.1` (servidor WSGI en Linux). En producción WhiteNoise sirve los recursos recopilados en `staticfiles/` con nombres versionados y compresión cuando reduce el tamaño. Los módulos JavaScript con importaciones relativas también pueden cargar los archivos originales recopilados. El entorno local usa el almacenamiento de estáticos normal de Django y las pruebas locales pueden ejecutarse antes de recopilar los archivos.

### Configuración del servicio

1. Para reproducir el despliegue, conecta el repositorio a un **Web Service** de Python en Render. Crea una base PostgreSQL vacía en la misma región y cuenta. Usa la URL interna en el servicio. La configuración exige TLS con `sslmode=require` por defecto y conserva un modo de verificación más estricto cuando se especifica. En la URL interna de Render, los certificados autofirmados requieren `require`. Las conexiones se reutilizan hasta 60 segundos y Django comprueba su estado antes de reutilizarlas. [Conexión a Render Postgres](https://render.com/docs/postgresql-creating-connecting#connect-to-your-database)
2. Define las variables en **Environment** del servicio. Genera una clave Django de producción distinta de la local. Render proporciona automáticamente su dominio público. Para dominios adicionales, configura el host sin esquema ni ruta, y registra en CSRF el origen HTTPS exacto si procede.
3. Usa estos comandos desde la raíz del proyecto. El build instala los requisitos, recopila estáticos y aplica migraciones sin interacción. Finaliza con error si falla un paso. La base empieza con las migraciones y sus datos iniciales, sin importar la base SQLite. El alta de demostración requiere activación expresa. [Guía de Django en Render](https://render.com/docs/deploy-django)

| Campo del servicio | Valor |
|---|---|
| Build Command | `bash build.sh` |
| Start Command | `gunicorn config.wsgi:application` |

| Variable | Uso en Render |
|---|---|
| `DJANGO_SECRET_KEY` | Clave privada de producción generada en el panel. |
| `DJANGO_DEBUG` | `False`. |
| `DATABASE_URL` | URL interna de la base PostgreSQL. Obligatoria. |
| `RENDER_EXTERNAL_HOSTNAME` | Render la provee. Se añade a los hosts autorizados y a los orígenes HTTPS de CSRF. |
| `DJANGO_ALLOWED_HOSTS` | Dominios explícitos adicionales, separados por comas. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes HTTPS explícitos adicionales, separados por comas. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Credenciales OAuth para habilitar Google en el servicio. |
| `CREAR_CUENTAS_DEMO`, `DEMO_ANA_PASSWORD`, `DEMO_BERTA_PASSWORD` | Solo para el despliegue que da de alta las cuentas de demostración. |

Django usa el esquema HTTPS comunicado por el proxy de Render, redirige HTTP a HTTPS, marca las cookies de sesión y CSRF como seguras y aplica HSTS por un día. El plazo corto permite verificar por primera vez el dominio y la configuración HTTPS antes de ampliar la duración. HSTS no se extiende a subdominios ni se solicita su precarga. [Lista de comprobación de Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

### Google OAuth en producción

La URI de redirección autorizada en Google Cloud es `https://apuntes-compartidos.onrender.com/accounts/google/login/callback/`. El acceso local conserva `http://127.0.0.1:8000/accounts/google/login/callback/`. Configura el ID y el secreto en las variables del servicio. Si el cliente está en modo de prueba, incluye al docente entre los usuarios autorizados cuando corresponda.

### Actualizaciones desde GitHub y persistencia

Render usa la rama `main` del repositorio de GitHub. Para publicar una actualización del código, sube el commit a esa rama y comprueba en Render qué commit se desplegó. Si el despliegue automático está activo, Render lo inicia al detectar el cambio. En caso contrario, usa **Manual Deploy → Deploy latest commit**.

Tras el redespliegue se comprobó que `demo_ana` y `demo_berta` seguían disponibles en PostgreSQL y podían iniciar sesión. La persistencia comprobada en ese redespliegue corresponde a las cuentas. La creación, consulta y eliminación de apuntes se verificaron durante la ejecución de Bruno en producción.

### Alta temporal de las cuentas de demostración

1. Genera dos contraseñas nuevas y distintas de las locales, con el alfabeto seguro para URLs del ejemplo de instalación. Guárdalas en un gestor privado para cargarlas luego en Bruno.
2. En **Environment** de Render agrega temporalmente `CREAR_CUENTAS_DEMO=true`, `DEMO_ANA_PASSWORD` y `DEMO_BERTA_PASSWORD`. Guarda y lanza un despliegue que ejecute el build. Tras migrar, el build invoca `python manage.py crear_cuentas_demo`.
3. Comprueba en el registro de construcción el número de cuentas creadas. El comando comprueba ambas identidades en una transacción y conserva las contraseñas de las cuentas compatibles ya existentes. Si informa una colisión, verifica la identidad antes de volver a lanzar el build. Esta comprobación opera en la aplicación y conserva las limitaciones de concurrencia de los correos de Django documentadas abajo.
4. Retira las tres variables del panel tras el alta y despliega de nuevo con la configuración limpia. Las cuentas permanecen en PostgreSQL. El procedimiento funciona sin el acceso a Shell que no ofrece el plan gratuito.

### Límites del plan gratuito

El servicio puede suspenderse tras 15 minutos sin tráfico y demorar en responder al reactivarse. Su disco local es efímero. PostgreSQL gratuito expira **30 días después de su creación**. Registra esa fecha cuando se cree la base y comprueba que cubra la revisión. El plan gratuito no ofrece consola ni SSH. [Servicios gratuitos de Render](https://render.com/docs/free)

## Pruebas y límites

```powershell
& $pythonVenv --version
& $pythonVenv -m pip check
& $pythonVenv manage.py check
& $pythonVenv manage.py makemigrations --check --dry-run
& $pythonVenv manage.py test
```

- **Django:** 75 de 75 pruebas aprobadas con Python 3.11.9 en una base de pruebas temporal. `pip check` y `manage.py check` pasaron, y `makemigrations --check --dry-run` no detectó cambios.
- **Bruno 4.4.0:** 29 de 29 solicitudes aprobadas en **Local** y 29 de 29 en **Render** por HTTPS. En producción se comprobó la renovación de JWT, el CRUD, la búsqueda, los filtros, los permisos de Django Guardian y la revocación inmediata con el mismo JWT. Los dos apuntes temporales creados por la ejecución se eliminaron con respuestas HTTP 204.
- **Límites:** los apuntes compartidos son de solo lectura. Un JWT emitido antes de cerrar sesión puede seguir válido hasta expirar. La validación de correos opera en la aplicación y puede eludirse con escrituras directas o concurrentes.

### Respuestas HTTP observadas en Render

| Código HTTP | Respuestas | Comprobación |
|---|---:|---|
| 200 | 15 | Autenticación, renovación, consultas, actualizaciones, compartición y revocación. |
| 201 | 2 | Creación de los apuntes temporales. |
| 204 | 2 | Eliminación de ambos apuntes temporales. |
| 400 | 2 | Rechazo de un filtro inválido y un título en blanco. |
| 401 | 3 | Rechazo de credenciales incorrectas, ausencia de JWT y JWT inválido. |
| 403 | 3 | Rechazo de edición, eliminación y redistribución por parte del destinatario. |
| 404 | 2 | Acceso denegado antes de compartir y tras revocar el permiso. |

Las respuestas 400, 401, 403 y 404 fueron las esperadas. Cada una confirmó que la API aplicó correctamente la validación, autenticación o autorización del caso.
