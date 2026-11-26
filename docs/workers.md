# Don Dejuancho - Workers

## Procesos

- FastAPI: API REST y recepcion de webhooks.
- Event Worker: procesamiento de eventos persistentes.
- Outbox Worker: envio de notificaciones persistentes.

## Ejecucion

Desde el directorio backend y con el entorno virtual activo:

    python3.11 -m app.workers.cli events

    python3.11 -m app.workers.cli outbox

## Configuracion

| Variable | Valor predeterminado |
|---|---|
| WORKER_BATCH_SIZE | 20 |
| WORKER_POLL_SECONDS | 2 |
| WORKER_ERROR_SECONDS | 10 |
| WORKER_RECOVERY_SECONDS | 60 |

## Integraciones

N8N_ENABLED=false utiliza el motor conversacional local.

N8N_ENABLED=true delega la orquestacion a n8n.

WHATSAPP_ENABLED=false impide iniciar el outbox real.

## Recuperacion

Los workers recuperan bloqueos vencidos al iniciar y
periodicamente durante su ejecucion.

Las entregas inciertas no se reenvian automaticamente.

## Apagado controlado

SIGTERM y SIGINT solicitan la detencion del proceso.

El runner deja finalizar el registro actual antes de salir.

El cliente HTTP y las conexiones PostgreSQL se liberan
al finalizar la ejecucion.

## Requisitos

- PostgreSQL disponible.
- Migraciones aplicadas.
- Restaurante activo y registrado.
- Credenciales validas para las integraciones habilitadas.

## Pendientes de produccion

- Validacion real de concurrencia.
- Orden de procesamiento y entrega.
- Confirmaciones anticipadas del proveedor.
- Plantillas de WhatsApp y ventana de 24 horas.
- Supervisión y reinicio mediante Docker.
- Limites efectivos de ejecucion y bloqueo de operaciones.
