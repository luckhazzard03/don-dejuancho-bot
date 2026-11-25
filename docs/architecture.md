
## Fase 11 - Arquitectura de persistencia

- 11 repositorios SQLAlchemy implementados.
- Interfaces de dominio y mappers completos.
- 1699 pruebas unitarias exitosas.
- Cobertura de persistencia: 100% (2090 instrucciones).
- Control de concurrencia, idempotencia y recuperacion de eventos.
- CI configurado con variables de entorno exclusivas de pruebas.
- CD desactivado hasta configurar Hostinger.
- Validacion CI local exitosa.

Pendiente: pruebas transaccionales reales con PostgreSQL.

## Fase 13 - Capa de servicios

Servicios implementados:

- CatalogService
- ModifierService
- CustomerService
- AuthService
- CartService
- OrderService
- PaymentService
- ConversationService
- EventService
- NotificationService

Caracteristicas:

- Arquitectura SOLID e inversion de dependencias.
- Gestion transaccional mediante Unit of Work.
- Validacion de reglas comerciales.
- Autorizacion mediante RBAC.
- Patron Transactional Outbox.
- Control de idempotencia.
- Gestion de pagos y devoluciones.
- Sesiones de conversacion y atencion humana.
- Politica centralizada de reintentos.
- Recuperacion de bloqueos y Dead Letter.
- Contratos de integracion de mensajeria.

Validacion:

- 1771 pruebas unitarias exitosas.
- Ruff y compilacion aprobados.
- Advertencia de Starlette no bloqueante.

Pendientes:

- Endpoints REST y esquemas Pydantic.
- Procesamiento atomico del chatbot.
- Integraciones WhatsApp y n8n.
- Confirmaciones de entrega y lectura.
- Validacion de concurrencia y transacciones reales.
- Politicas comerciales de descuentos y domicilios.

## Fase 14 - API REST

- Autenticacion JWT y validacion de usuarios activos.
- Control de acceso RBAC por permisos.
- Esquemas Pydantic para solicitudes y respuestas.
- Endpoints de categorias, productos y modificadores.
- Gestion de clientes y direcciones.
- Gestion de carritos, pedidos, pagos y devoluciones.
- Administracion de conversaciones y atencion humana.
- Consulta de eventos y notificaciones.
- Serializacion JSON de excepciones con UUID.
- 59 operaciones REST implementadas.
- 1866 pruebas unitarias aprobadas.
- Ruff y compilacion aprobados.

Pendientes:
- Validacion contra PostgreSQL real.
- Configuracion de tarifas de domicilio.
- Politica de cancelacion de pedidos pagados.
- Integracion WhatsApp y n8n.
- Procesamiento asincrono y despliegue.
