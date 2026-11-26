# Don Dejuancho Bot

Plataforma de automatización y gestión de pedidos para
Comidas Rápidas Don Dejuancho.

Desarrollado por LORDART DYC.

## 1. Descripción del proyecto

Don Dejuancho Bot es una solución backend diseñada para
automatizar la atención al cliente, la consulta del catálogo,
la gestión de pedidos y las operaciones comerciales del
restaurante mediante WhatsApp.

El sistema utiliza un motor conversacional basado en estados
y reglas de negocio, sin depender de inteligencia artificial
generativa.

FastAPI centraliza la lógica comercial, PostgreSQL almacena
la información y n8n permite orquestar las automatizaciones.

## 2. Funcionalidades

- Gestión de restaurantes.
- Administración de usuarios y roles.
- Autenticación JWT.
- Autenticación OAuth2 desde Swagger.
- Control de acceso basado en roles (RBAC).
- Gestión de categorías y productos.
- Gestión de modificadores y adicionales.
- Administración de clientes y direcciones.
- Carritos de compras.
- Gestión de pedidos.
- Métodos de pago y registro de pagos.
- Gestión de devoluciones.
- Historial de estados de pedidos.
- Motor conversacional.
- Integración con WhatsApp Cloud API.
- Orquestación de procesos mediante n8n.
- Procesamiento asíncrono mediante workers.
- Reintentos y recuperación de eventos.
- Patrón Transactional Outbox.
- Prevención de procesamiento duplicado mediante idempotencia.

Las integraciones externas y los flujos comerciales completos
se encuentran pendientes de validación integral.

## 3. Tecnologías y versiones

| Tecnología | Versión |
|---|---|
| Python | 3.11.15 |
| Ubuntu | 22.04 LTS |
| WSL | 2 |
| FastAPI | 0.165.0 |
| PostgreSQL | 16 |
| SQLAlchemy | 2.1.9 |
| Alembic | 1.20.1 |
| Psycopg | 3.3.9 |
| Pydantic | 2.14.4 |
| Pydantic Settings | 2.16.3 |
| Uvicorn | 0.54.0 |
| HTTPX | 0.28.1 |
| PyJWT | 2.15.1 |
| Pwdlib | 0.4.2 |
| Argon2 CFFI | 25.1.0 |
| Pytest | 9.2.0 |
| Ruff | 0.17.6 |
| Docker Engine | 29.9.2 |
| Docker Desktop | 4.97.0 |
| Docker Compose | 5.6.1 |
| n8n | Pendiente de fijar versión estable |
| WhatsApp | Cloud API de Meta |

Las dependencias de Python están fijadas en:

`backend/requirements.lock.txt`

Las versiones de Docker corresponden al entorno de desarrollo
utilizado durante la implementación.

## 4. Arquitectura

El proyecto utiliza una arquitectura monolítica modular,
aplicando programación orientada a objetos, principios SOLID
y separación de responsabilidades.

### Patrones de diseño

- Repository Pattern.
- Service Layer.
- Unit of Work.
- Dependency Injection.
- Factory Pattern.
- Strategy Pattern.
- State Pattern.
- Adapter Pattern.
- Transactional Outbox.

### Flujo de procesamiento

```mermaid
flowchart TD
    A[Cliente WhatsApp] --> B[WhatsApp Cloud API]
    B --> C[FastAPI Webhook]
    C --> D[(PostgreSQL)]
    D --> E[Event Worker]
    E --> F[n8n]
    F --> G[Motor conversacional FastAPI]
    G --> H[Servicios comerciales]
    H --> D
    D --> I[Outbox Worker]
    I --> B
    B --> A
```

FastAPI es responsable de las reglas de negocio.

n8n actúa como orquestador y no modifica directamente las
tablas comerciales de PostgreSQL.

El Outbox Worker es responsable del envío de notificaciones
hacia WhatsApp.

## 5. Estructura del proyecto

```text
don-dejuancho-bot/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── chatbot/
│   │   ├── core/
│   │   ├── db/
│   │   ├── domain/
│   │   ├── integrations/
│   │   ├── mappers/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── workers/
│   │   └── main.py
│   ├── migrations/
│   ├── scripts/
│   ├── tests/
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements.lock.txt
├── database/
├── diagrams/
├── docs/
├── n8n/
│   └── workflows/
├── docker-compose.yml
├── docker-compose.dev.yml
├── docker-compose.prod.yml
├── .env.example
├── .gitignore
└── README.md
```

## 6. Requisitos previos

Para desarrollo local:

- Git.
- Python 3.11.
- Docker Desktop o Docker Engine.
- Docker Compose.
- Ubuntu o una distribución Linux compatible.
- WSL2 cuando se trabaja desde Windows.
- Visual Studio Code (opcional).

Para ejecutar el sistema mediante Docker no es obligatorio
instalar Python ni PostgreSQL directamente en el equipo.

## 7. Clonar el repositorio

```bash
git clone https://github.com/luckhazzard03/don-dejuancho-bot.git

cd don-dejuancho-bot

git checkout develop
```

El acceso al repositorio dependerá de los permisos asignados
en GitHub.

## 8. Instalación de Python en Ubuntu

Si Python 3.11 está disponible en los repositorios configurados:

```bash
sudo apt update

sudo apt install -y \
    python3.11 \
    python3.11-venv \
    python3.11-dev \
    git \
    curl
```

Verificar la instalación:

```bash
python3.11 --version
```

Si la distribución no dispone de Python 3.11 en sus
repositorios, deberá instalarse mediante una fuente compatible.

## 9. Crear el entorno virtual

Desde la raíz del proyecto:

```bash
python3.11 -m venv .venv

source .venv/bin/activate

python3.11 -m pip install --upgrade pip

python3.11 -m pip install \
    -r backend/requirements.lock.txt
```

Verificar dependencias:

```bash
python3.11 -m pip check
```

Desactivar el entorno virtual:

```bash
deactivate
```

## 10. Variables de entorno

Crear el archivo de configuración local:

```bash
cp -n .env.example .env

chmod 600 .env
```

Completar las variables requeridas en `.env`.

### Aplicación

- APP_NAME
- APP_ENV
- APP_DEBUG
- APP_VERSION
- LOG_LEVEL

### PostgreSQL

- POSTGRES_HOST
- POSTGRES_PORT
- POSTGRES_DB
- POSTGRES_USER
- POSTGRES_PASSWORD

### Seguridad

- JWT_SECRET_KEY
- JWT_ALGORITHM
- INTERNAL_API_TOKEN

### Restaurante

- BUSINESS_NAME
- BUSINESS_SLUG
- BUSINESS_TIMEZONE
- BUSINESS_CURRENCY
- BUSINESS_PHONE

### n8n

- N8N_ENABLED
- N8N_BASE_URL
- N8N_WEBHOOK_PATH
- N8N_WEBHOOK_TOKEN
- N8N_ENCRYPTION_KEY
- N8N_IMAGE_TAG
- N8N_PUBLIC_HOST

### WhatsApp

- WHATSAPP_ENABLED
- WHATSAPP_API_VERSION
- WHATSAPP_PHONE_NUMBER_ID
- WHATSAPP_BUSINESS_ACCOUNT_ID
- WHATSAPP_ACCESS_TOKEN
- WHATSAPP_APP_SECRET
- WHATSAPP_VERIFY_TOKEN

Consultar `.env.example` y `backend/app/core/config.py`
para conocer los nombres exactos, valores predeterminados
y requisitos de cada variable.

No almacenar credenciales reales en GitHub.

Para generar secretos aleatorios:

```bash
python3.11 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Generar un secreto independiente para cada credencial.

Durante las pruebas iniciales mantener:

```dotenv
N8N_ENABLED=false
WHATSAPP_ENABLED=false
```

## 11. Servicios Docker

| Servicio | Responsabilidad | Puerto local |
|---|---|---|
| backend | API REST FastAPI | 8000 |
| postgres | Base de datos PostgreSQL | 5434 |
| migrate | Migraciones Alembic | No aplica |
| event-worker | Procesamiento de eventos | No aplica |
| outbox-worker | Envío de notificaciones | No aplica |
| n8n | Orquestación de automatizaciones | 5679 |

Los puertos de desarrollo se publican en localhost.

PostgreSQL utiliza el puerto 5432 dentro de la red Docker.
n8n utiliza el puerto 5678 dentro de la red Docker.

FastAPI, Alembic y los workers comparten la misma imagen
del backend.

## 12. Verificar Docker

```bash
docker version

docker compose version

docker info

docker ps
```

Validar la configuración:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    config --quiet
```

## 13. Construir el backend

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    build backend
```

## 14. Iniciar PostgreSQL

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    up -d --wait postgres
```

Verificar el estado:

```bash
docker compose ps

docker compose logs --tail=30 postgres
```

## 15. Migraciones de base de datos

El esquema se administra mediante Alembic.

Aplicar las migraciones:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    run --rm migrate
```

Consultar las tablas:

```bash
docker compose exec postgres sh -c \
'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'
```

La migración inicial contiene 24 tablas comerciales y
una tabla adicional para el control de versiones de Alembic.

Revisión inicial:

`0001_initial_schema`

## 16. Inicializar el restaurante y los roles

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    run --rm --no-deps backend \
    python -m scripts.seed_database
```

Roles disponibles:

| Rol | Responsabilidad |
|---|---|
| superadmin | Administración general |
| owner | Propietario |
| admin | Administración operativa |
| cashier | Pedidos y pagos |
| kitchen | Preparación de pedidos |
| dispatcher | Despacho y entrega |

## 17. Crear el usuario propietario

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    run --rm --no-deps backend \
    python -m scripts.create_owner
```

El comando solicita:

- Nombre completo.
- Correo electrónico.
- Contraseña.
- Confirmación de contraseña.

La contraseña debe tener entre 12 y 128 caracteres.

Se almacena mediante hash Argon2id.

No existen credenciales administrativas predeterminadas.

Este procedimiento se realiza una sola vez para el
propietario inicial.

## 18. Iniciar FastAPI

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    up -d --wait backend
```

Verificar el servicio:

```bash
curl -fsS http://localhost:8000/api/v1/health
```

## 19. Documentación de la API

| Recurso | URL |
|---|---|
| Swagger UI | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| OpenAPI | http://localhost:8000/openapi.json |
| Healthcheck | http://localhost:8000/api/v1/health |

Swagger, ReDoc y OpenAPI están deshabilitados en producción.

## 20. Autenticación

El sistema utiliza JWT y control de acceso RBAC.

### Autenticación desde Swagger

1. Ingresar a http://localhost:8000/docs.
2. Pulsar Authorize.
3. Seleccionar StaffBearer.
4. Ingresar el correo electrónico en username.
5. Ingresar la contraseña.
6. Dejar client_id y client_secret vacíos.
7. Pulsar Authorize.
8. Cerrar la ventana.

Swagger obtiene automáticamente el JWT mediante:

`POST /api/v1/auth/token`

El identificador del restaurante se resuelve mediante
BUSINESS_SLUG.

No es necesario copiar ni pegar el JWT manualmente.

Verificar el usuario autenticado mediante:

`GET /api/v1/auth/me`

### Autenticación JSON

El endpoint tradicional permanece disponible:

`POST /api/v1/auth/login`

Recibe:

- restaurant_id
- email
- password

El flujo OAuth2 de contraseña se utiliza para facilitar
las pruebas de desarrollo en Swagger.

No constituye el diseño definitivo de autenticación del
futuro frontend de producción.

### Autenticación interna

Los servicios internos utilizan el encabezado:

`X-Internal-Token`

Su valor corresponde a INTERNAL_API_TOKEN.

Esta credencial es independiente del JWT de los empleados
y se utiliza para proteger la comunicación entre n8n
y FastAPI.

## 21. Workers

### Event Worker

Responsable de:

- Procesar eventos pendientes.
- Ejecutar operaciones comerciales.
- Gestionar reintentos.
- Recuperar eventos bloqueados.
- Invocar n8n cuando la integración está habilitada.

Ejecución mediante Docker:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    --profile workers \
    up -d event-worker
```

### Outbox Worker

Responsable de:

- Procesar notificaciones pendientes.
- Enviar mensajes mediante WhatsApp Cloud API.
- Gestionar errores y reintentos.
- Registrar resultados de entrega.

Requiere WHATSAPP_ENABLED=true y credenciales válidas.

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    --profile whatsapp \
    up -d outbox-worker
```

Consultar los comandos disponibles:

```bash
cd backend

python3.11 -m app.workers.cli --help
```

La ejecución integral de los workers todavía se encuentra
pendiente de validación.

## 22. Integración con n8n

Iniciar el servicio:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    --profile automation \
    up -d n8n
```

Acceder a:

http://localhost:5679

Importar el workflow:

`n8n/workflows/incoming_messages.json`

Configurar las credenciales correspondientes a:

- X-Webhook-Token
- X-Internal-Token

URL interna de FastAPI desde n8n:

`http://backend:8000/api/v1/chatbot/process`

n8n no debe enviar nuevamente los mensajes que administra
el Outbox Worker.

La integración completa con n8n se encuentra pendiente
de pruebas reales.

## 23. Integración con WhatsApp

La integración utiliza WhatsApp Cloud API de Meta.

Requiere:

- Cuenta de desarrollador de Meta.
- Aplicación configurada para WhatsApp.
- WhatsApp Business Account.
- Phone Number ID.
- Access Token.
- App Secret.
- Verify Token.
- Endpoint HTTPS públicamente accesible.

Webhook:

`/api/v1/webhooks/whatsapp`

El sistema contempla:

- Validación de firma HMAC.
- Normalización de mensajes.
- Registro de eventos.
- Idempotencia.
- Procesamiento conversacional.
- Envío de respuestas.
- Estados de entrega y lectura.

No habilitar la integración hasta completar la configuración
de Meta y las pruebas correspondientes.

## 24. Ejecutar pruebas

Desde la raíz del proyecto:

```bash
source .venv/bin/activate

cd backend

python3.11 -m pytest tests/unit/ -q
```

Ejecutar pruebas con cobertura:

```bash
python3.11 -m pytest tests/unit/ \
    --cov=app \
    --cov-report=term-missing
```

Generar reporte HTML:

```bash
python3.11 -m pytest tests/unit/ \
    --cov=app \
    --cov-report=html
```

## 25. Calidad del código

Verificar código:

```bash
python3.11 -m ruff check app tests scripts
```

Corregir automáticamente:

```bash
python3.11 -m ruff check app tests scripts --fix
```

Aplicar formato:

```bash
python3.11 -m ruff format app tests scripts
```

Compilar:

```bash
python3.11 -m compileall -q app tests scripts migrations
```

Validación general:

```bash
python3.11 -m pip check && \
python3.11 -m ruff check app tests scripts && \
python3.11 -m compileall -q app tests scripts migrations && \
python3.11 -m pytest tests/unit/ -q && \
python3.11 -m alembic heads && \
git diff --check
```

## 26. Ejecución sin Docker para el backend

Requiere PostgreSQL disponible y correctamente configurado
en el archivo .env.

```bash
source .venv/bin/activate

cd backend

python3.11 -m uvicorn app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --reload
```

## 27. Actualizar el backend en Docker

Después de modificar el código:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    build backend && \
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    up -d --no-deps --wait backend
```

Si existen cambios de esquema, aplicar las migraciones
correspondientes antes de iniciar la nueva versión.

## 28. Administración de contenedores

Consultar servicios:

```bash
docker compose ps
```

Consultar logs:

```bash
docker compose logs --tail=50 backend

docker compose logs --tail=50 postgres

docker compose logs --tail=50 event-worker

docker compose logs --tail=50 outbox-worker
```

Monitorear consumo de recursos:

```bash
docker stats
```

Detener servicios sin eliminar información:

```bash
docker compose \
    -f docker-compose.yml \
    -f docker-compose.dev.yml \
    stop
```

Los datos permanecen almacenados en los volúmenes
persistentes.

No ejecutar docker compose down -v si se desea conservar
la información de PostgreSQL y n8n.

## 29. Seguridad

- Contraseñas protegidas mediante Argon2id.
- Autenticación JWT.
- Control de acceso RBAC.
- Credenciales internas independientes.
- Validación de firmas de WhatsApp.
- Variables sensibles fuera del repositorio.
- Contenedor backend ejecutado sin privilegios root.
- PostgreSQL sin exposición pública en producción.
- Aislamiento lógico mediante restaurant_id.
- Documentación deshabilitada en producción.
- HTTPS requerido para el despliegue definitivo.

La revisión integral de seguridad, concurrencia y
recuperación permanece pendiente.

## 30. Control de versiones

Ramas principales:

- main: versiones estables.
- develop: integración y desarrollo.

Convenciones de commits:

- feat: nuevas funcionalidades.
- fix: corrección de errores.
- docs: documentación.
- refactor: mejoras de estructura.
- test: pruebas.
- chore: mantenimiento.

## 31. Despliegue en producción

El despliegue previsto contempla:

- VPS Hostinger.
- Ubuntu Server.
- Docker Engine.
- Docker Compose.
- Nginx como proxy inverso.
- Certificados HTTPS.
- PostgreSQL persistente.
- Copias de seguridad.
- FastAPI.
- Workers.
- n8n.
- WhatsApp Cloud API.

El despliegue definitivo todavía no ha sido realizado.

## 32. Estado del proyecto

Última actualización: 26 de noviembre de 2026.

| Componente | Estado |
|---|---|
| Arquitectura backend | Implementada |
| Modelos y repositorios | Implementados |
| Servicios comerciales | Implementados |
| API REST | Implementada |
| JWT y RBAC | Validados |
| OAuth2 en Swagger | Implementado |
| Motor conversacional | Implementado |
| Docker | Validado |
| PostgreSQL | Validado |
| Migraciones Alembic | Ejecutadas |
| Restaurante y roles | Registrados |
| Usuario propietario | Registrado |
| Event Worker | Pendiente de integración real |
| Outbox Worker | Pendiente de integración real |
| n8n | Pendiente de integración real |
| WhatsApp | Pendiente de integración real |
| Datos comerciales | Pendientes de carga |
| Pruebas comerciales | Pendientes |
| Producción | Pendiente |

La última validación completa anterior al cambio OAuth2
registró 2.070 pruebas unitarias aprobadas.

La actualización de autenticación requiere confirmar
nuevamente la suite completa.

Fase actual: 19 - Integración del sistema.

Próxima actividad: 19.8 - Integración de workers y n8n.

## 33. Autor

Desarrollado por LORDART DYC.

Proyecto de automatización, ingeniería de software y
gestión comercial para Comidas Rápidas Don Dejuancho.

