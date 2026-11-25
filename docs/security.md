# Arquitectura de seguridad — Don Dejuancho

## 1. Objetivo

Proteger las operaciones administrativas, comerciales
y automatizaciones internas del restaurante.

## 2. Seguridad de contraseñas

- Algoritmo Argon2id.
- Politica de validacion de contraseñas.
- Salt independiente por contraseña.
- Verificacion y actualizacion de hashes.
- Prohibicion de almacenar contraseñas en texto plano.

## 3. Autenticacion JWT

- Algoritmo HS256.
- Vigencia inicial de 30 minutos.
- Identificador unico por token.
- Validacion de firma, emisor y audiencia.
- Validacion de expiracion.
- Transporte mediante Authorization: Bearer.
- Clave secreta independiente.

## 4. Autorizacion RBAC

Roles definidos:

- SUPERADMIN
- OWNER
- ADMIN
- CASHIER
- KITCHEN
- DISPATCHER

La autorizacion aplica el principio de minimo privilegio.

Los cambios de estado de pedidos requieren permisos
especificos y validacion de las reglas del dominio.

## 5. Comunicacion interna

### n8n hacia FastAPI

- Header: X-Internal-Token
- Variable: INTERNAL_API_TOKEN

### FastAPI hacia n8n

- Header: X-Webhook-Token
- Variable: N8N_WEBHOOK_TOKEN

Las credenciales son independientes.
La comparacion de tokens utiliza compare_digest.

## 6. Dependencias de FastAPI

- TokenClaimsDep
- InternalAuthDep
- RequirePermissions

Las dependencias permiten reutilizar los controles
de autenticacion y autorizacion.

## 7. Manejo de excepciones

- HTTP 400: error de negocio.
- HTTP 401: autenticacion invalida.
- HTTP 403: acceso denegado.
- HTTP 404: recurso no encontrado.
- HTTP 409: conflicto de negocio.
- HTTP 422: error de validacion.
- HTTP 500: error interno inesperado.

## 8. Validacion de la fase 10

- 26 pruebas de contraseñas.
- 46 pruebas de JWT.
- 68 pruebas de RBAC.
- 45 pruebas de autenticacion interna.
- 54 pruebas de seguridad HTTP.
- 239 pruebas nuevas.
- 465 pruebas acumuladas aprobadas.
- Ruff sin errores.
- Compilacion Python correcta.
- Dependencias sin conflictos declarados.

Advertencia pendiente:
StarletteDeprecationWarning relacionada con HTTPX
y TestClient. No bloquea las pruebas actuales.

## 9. Controles pendientes antes de produccion

- Validacion del usuario activo en PostgreSQL.
- Consulta del rol vigente.
- Revocacion de sesiones.
- Limitacion de intentos de autenticacion.
- Validacion HMAC de WhatsApp.
- Proteccion efectiva de endpoints comerciales.
- Rotacion de credenciales.
- Auditoria de operaciones.
- Filtrado de datos sensibles por rol.
- HTTPS mediante Nginx.
- Restricciones de acceso a servicios internos.
- Idempotencia y proteccion contra solicitudes repetidas.
- Pruebas de integracion con PostgreSQL y n8n.

## 10. Tecnologias

- Python 3.11
- FastAPI
- PyJWT
- Argon2id
- PostgreSQL
- n8n
- Pytest
- Ruff

La fase 10 implementa las bases de seguridad.
No constituye una certificacion de seguridad
ni una validacion completa de produccion.
