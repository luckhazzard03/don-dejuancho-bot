from enum import StrEnum


class Permission(StrEnum):
    """Permisos de acceso a las operaciones del sistema."""

    # Administracion del restaurante
    RESTAURANT_READ = "restaurant:read"
    RESTAURANT_UPDATE = "restaurant:update"

    # Usuarios y empleados
    USER_READ = "user:read"
    USER_CREATE = "user:create"
    USER_UPDATE = "user:update"
    USER_DEACTIVATE = "user:deactivate"
    USER_ASSIGN_ROLE = "user:assign_role"

    # Categorias
    CATEGORY_READ = "category:read"
    CATEGORY_CREATE = "category:create"
    CATEGORY_UPDATE = "category:update"
    CATEGORY_DEACTIVATE = "category:deactivate"

    # Productos
    PRODUCT_READ = "product:read"
    PRODUCT_CREATE = "product:create"
    PRODUCT_UPDATE = "product:update"
    PRODUCT_DEACTIVATE = "product:deactivate"
    PRODUCT_AVAILABILITY = "product:availability"
    PRODUCT_VERIFY_PRICE = "product:verify_price"

    # Modificadores
    MODIFIER_READ = "modifier:read"
    MODIFIER_CREATE = "modifier:create"
    MODIFIER_UPDATE = "modifier:update"
    MODIFIER_DEACTIVATE = "modifier:deactivate"

    # Clientes
    CUSTOMER_READ = "customer:read"
    CUSTOMER_CREATE = "customer:create"
    CUSTOMER_UPDATE = "customer:update"

    # Carritos
    CART_READ = "cart:read"
    CART_CREATE = "cart:create"
    CART_UPDATE = "cart:update"
    CART_CHECKOUT = "cart:checkout"

    # Pedidos
    ORDER_READ = "order:read"
    ORDER_CREATE = "order:create"
    ORDER_ACCEPT = "order:accept"
    ORDER_REJECT = "order:reject"
    ORDER_PREPARE = "order:prepare"
    ORDER_READY = "order:ready"
    ORDER_DISPATCH = "order:dispatch"
    ORDER_DELIVER = "order:deliver"
    ORDER_CANCEL = "order:cancel"

    # Metodos de pago
    PAYMENT_METHOD_READ = "payment_method:read"
    PAYMENT_METHOD_MANAGE = "payment_method:manage"

    # Pagos
    PAYMENT_READ = "payment:read"
    PAYMENT_CREATE = "payment:create"
    PAYMENT_CONFIRM = "payment:confirm"
    PAYMENT_FAIL = "payment:fail"

    # Devoluciones
    REFUND_READ = "refund:read"
    REFUND_CREATE = "refund:create"
    REFUND_CONFIRM = "refund:confirm"
    REFUND_CANCEL = "refund:cancel"

    # Conversaciones
    CONVERSATION_READ = "conversation:read"
    CONVERSATION_HANDOFF = "conversation:handoff"
    CONVERSATION_ASSIGN = "conversation:assign"
    CONVERSATION_RESUME = "conversation:resume"
    CONVERSATION_RESET = "conversation:reset"

    # Notificaciones
    NOTIFICATION_READ = "notification:read"
    NOTIFICATION_RETRY = "notification:retry"

    # Reportes
    REPORT_SALES = "report:sales"
    REPORT_ORDERS = "report:orders"
    REPORT_CUSTOMERS = "report:customers"
    REPORT_PAYMENTS = "report:payments"

    # Auditoria y operaciones tecnicas
    AUDIT_READ = "audit:read"
    EVENT_READ = "event:read"
    EVENT_RETRY = "event:retry"
    SYSTEM_MANAGE = "system:manage"
