BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_initial_schema

CREATE TABLE restaurants (
    name VARCHAR(150) NOT NULL, 
    slug VARCHAR(100) NOT NULL, 
    nit VARCHAR(30), 
    email VARCHAR(150), 
    phone VARCHAR(20), 
    address TEXT, 
    timezone VARCHAR(60) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_restaurants PRIMARY KEY (id), 
    CONSTRAINT uq_restaurants_slug UNIQUE (slug)
);

CREATE TABLE roles (
    id SMALLSERIAL NOT NULL, 
    code VARCHAR(40) NOT NULL, 
    name VARCHAR(80) NOT NULL, 
    description VARCHAR(255), 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_roles PRIMARY KEY (id), 
    CONSTRAINT uq_roles_code UNIQUE (code)
);

CREATE TABLE categories (
    restaurant_id UUID NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    description TEXT, 
    sort_order INTEGER DEFAULT '0' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_categories PRIMARY KEY (id), 
    CONSTRAINT ck_categories_sort_order_non_negative CHECK (sort_order >= 0), 
    CONSTRAINT fk_categories_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_categories_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_categories_restaurant_name UNIQUE (restaurant_id, name)
);

CREATE INDEX ix_categories_restaurant_id ON categories (restaurant_id);

CREATE TABLE customers (
    restaurant_id UUID NOT NULL, 
    phone VARCHAR(20) NOT NULL, 
    full_name VARCHAR(150), 
    email VARCHAR(150), 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_customers PRIMARY KEY (id), 
    CONSTRAINT fk_customers_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_customers_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_customers_restaurant_phone UNIQUE (restaurant_id, phone)
);

CREATE INDEX ix_customers_restaurant_id ON customers (restaurant_id);

CREATE TABLE modifier_groups (
    restaurant_id UUID NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    min_select INTEGER NOT NULL, 
    max_select INTEGER NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_modifier_groups PRIMARY KEY (id), 
    CONSTRAINT ck_modifier_groups_max_select_valid CHECK (max_select >= min_select), 
    CONSTRAINT ck_modifier_groups_min_select_valid CHECK (min_select >= 0), 
    CONSTRAINT fk_modifier_groups_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_modifier_groups_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_modifier_groups_restaurant_id ON modifier_groups (restaurant_id);

CREATE TABLE payment_methods (
    restaurant_id UUID NOT NULL, 
    code VARCHAR(50) NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    description TEXT, 
    instructions TEXT, 
    requires_reference BOOLEAN DEFAULT 'false' NOT NULL, 
    requires_receipt BOOLEAN DEFAULT 'false' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_payment_methods PRIMARY KEY (id), 
    CONSTRAINT fk_payment_methods_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payment_methods_restaurant_code UNIQUE (restaurant_id, code), 
    CONSTRAINT uq_payment_methods_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_payment_methods_restaurant_id ON payment_methods (restaurant_id);

CREATE TABLE users (
    restaurant_id UUID NOT NULL, 
    role_id SMALLINT NOT NULL, 
    full_name VARCHAR(150) NOT NULL, 
    email VARCHAR(150) NOT NULL, 
    password_hash TEXT NOT NULL, 
    phone VARCHAR(20), 
    whatsapp_authorized BOOLEAN DEFAULT 'false' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT fk_users_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_users_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_users_email UNIQUE (email), 
    CONSTRAINT uq_users_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_users_restaurant_phone UNIQUE (restaurant_id, phone)
);

CREATE INDEX ix_users_restaurant_id ON users (restaurant_id);

CREATE TABLE carts (
    restaurant_id UUID NOT NULL, 
    customer_id UUID NOT NULL, 
    status VARCHAR(9) DEFAULT 'active' NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    notes TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_carts PRIMARY KEY (id), 
    CONSTRAINT fk_carts_restaurant_id_customers FOREIGN KEY(restaurant_id, customer_id) REFERENCES customers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_carts_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_carts_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT ck_carts_cart_status CHECK (status IN ('active', 'converted', 'abandoned', 'expired', 'cancelled'))
);

CREATE INDEX ix_carts_customer_id ON carts (customer_id);

CREATE INDEX ix_carts_restaurant_id ON carts (restaurant_id);

CREATE UNIQUE INDEX uq_active_cart_per_customer ON carts (restaurant_id, customer_id) WHERE status = 'active';

CREATE TABLE customer_addresses (
    restaurant_id UUID NOT NULL, 
    customer_id UUID NOT NULL, 
    label VARCHAR(50), 
    address TEXT NOT NULL, 
    neighborhood VARCHAR(100), 
    city VARCHAR(100) NOT NULL, 
    instructions TEXT, 
    is_default BOOLEAN DEFAULT 'false' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_customer_addresses PRIMARY KEY (id), 
    CONSTRAINT fk_customer_addresses_restaurant_id_customers FOREIGN KEY(restaurant_id, customer_id) REFERENCES customers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_customer_addresses_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT
);

CREATE INDEX ix_customer_addresses_customer_id ON customer_addresses (customer_id);

CREATE UNIQUE INDEX uq_customer_default_address ON customer_addresses (restaurant_id, customer_id) WHERE is_default = true AND active = true;

CREATE TABLE modifiers (
    restaurant_id UUID NOT NULL, 
    group_id UUID NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    extra_price NUMERIC(14, 2) NOT NULL, 
    available BOOLEAN DEFAULT 'true' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_modifiers PRIMARY KEY (id), 
    CONSTRAINT ck_modifiers_extra_price_non_negative CHECK (extra_price >= 0), 
    CONSTRAINT fk_modifiers_restaurant_id_modifier_groups FOREIGN KEY(restaurant_id, group_id) REFERENCES modifier_groups (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_modifiers_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_modifiers_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_modifiers_group_id ON modifiers (group_id);

CREATE INDEX ix_modifiers_restaurant_id ON modifiers (restaurant_id);

CREATE TABLE products (
    restaurant_id UUID NOT NULL, 
    category_id UUID NOT NULL, 
    name VARCHAR(150) NOT NULL, 
    description TEXT, 
    price NUMERIC(14, 2) NOT NULL, 
    image_url TEXT, 
    available BOOLEAN DEFAULT 'true' NOT NULL, 
    price_verified BOOLEAN DEFAULT 'false' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    active BOOLEAN DEFAULT 'true' NOT NULL, 
    CONSTRAINT pk_products PRIMARY KEY (id), 
    CONSTRAINT ck_products_price_non_negative CHECK (price >= 0), 
    CONSTRAINT fk_products_restaurant_id_categories FOREIGN KEY(restaurant_id, category_id) REFERENCES categories (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_products_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_products_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_products_category_id ON products (category_id);

CREATE INDEX ix_products_restaurant_id ON products (restaurant_id);

CREATE TABLE cart_items (
    restaurant_id UUID NOT NULL, 
    cart_id UUID NOT NULL, 
    product_id UUID NOT NULL, 
    quantity INTEGER DEFAULT '1' NOT NULL, 
    notes TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_cart_items PRIMARY KEY (id), 
    CONSTRAINT ck_cart_items_quantity_positive CHECK (quantity > 0), 
    CONSTRAINT fk_cart_items_restaurant_id_carts FOREIGN KEY(restaurant_id, cart_id) REFERENCES carts (restaurant_id, id) ON DELETE CASCADE, 
    CONSTRAINT fk_cart_items_restaurant_id_products FOREIGN KEY(restaurant_id, product_id) REFERENCES products (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_cart_items_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_cart_items_cart_id ON cart_items (cart_id);

CREATE INDEX ix_cart_items_product_id ON cart_items (product_id);

CREATE TABLE conversation_sessions (
    restaurant_id UUID NOT NULL, 
    customer_id UUID, 
    cart_id UUID, 
    assigned_user_id UUID, 
    phone VARCHAR(20) NOT NULL, 
    state VARCHAR(18) DEFAULT 'main_menu' NOT NULL, 
    status VARCHAR(13) DEFAULT 'active' NOT NULL, 
    context JSONB DEFAULT '{}'::jsonb NOT NULL, 
    version INTEGER DEFAULT '1' NOT NULL, 
    last_message_at TIMESTAMP WITH TIME ZONE, 
    last_customer_message_at TIMESTAMP WITH TIME ZONE, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    closed_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_conversation_sessions PRIMARY KEY (id), 
    CONSTRAINT ck_conversation_sessions_version_positive CHECK (version >= 1), 
    CONSTRAINT fk_conversation_sessions_restaurant_id_users FOREIGN KEY(restaurant_id, assigned_user_id) REFERENCES users (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_conversation_sessions_restaurant_id_carts FOREIGN KEY(restaurant_id, cart_id) REFERENCES carts (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_conversation_sessions_restaurant_id_customers FOREIGN KEY(restaurant_id, customer_id) REFERENCES customers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_conversation_sessions_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_conversation_sessions_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT ck_conversation_sessions_conversation_state CHECK (state IN ('main_menu', 'select_category', 'select_product', 'select_modifiers', 'select_quantity', 'cart_summary', 'select_fulfillment', 'enter_name', 'enter_address', 'select_payment', 'confirm_order', 'order_created', 'order_tracking', 'cancel_order', 'human_support')), 
    CONSTRAINT ck_conversation_sessions_conversation_status CHECK (status IN ('active', 'human_handoff', 'closed', 'expired'))
);

CREATE INDEX ix_conversation_sessions_customer_id ON conversation_sessions (customer_id);

CREATE INDEX ix_conversation_sessions_restaurant_id ON conversation_sessions (restaurant_id);

CREATE UNIQUE INDEX uq_open_conversation_per_phone ON conversation_sessions (restaurant_id, phone) WHERE status IN ('active', 'human_handoff');

CREATE TABLE orders (
    restaurant_id UUID NOT NULL, 
    customer_id UUID NOT NULL, 
    cart_id UUID, 
    order_number VARCHAR(40) NOT NULL, 
    status VARCHAR(10) DEFAULT 'pending' NOT NULL, 
    sales_channel VARCHAR(8) NOT NULL, 
    fulfillment_type VARCHAR(8) NOT NULL, 
    customer_name VARCHAR(150) NOT NULL, 
    customer_phone VARCHAR(20) NOT NULL, 
    delivery_address TEXT, 
    delivery_neighborhood VARCHAR(100), 
    delivery_city VARCHAR(100), 
    delivery_instructions TEXT, 
    currency VARCHAR(3) DEFAULT 'COP' NOT NULL, 
    subtotal NUMERIC(14, 2) NOT NULL, 
    delivery_fee NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
    discount NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
    total NUMERIC(14, 2) NOT NULL, 
    notes TEXT, 
    accepted_at TIMESTAMP WITH TIME ZONE, 
    preparing_at TIMESTAMP WITH TIME ZONE, 
    ready_at TIMESTAMP WITH TIME ZONE, 
    dispatched_at TIMESTAMP WITH TIME ZONE, 
    delivered_at TIMESTAMP WITH TIME ZONE, 
    cancelled_at TIMESTAMP WITH TIME ZONE, 
    cancellation_reason TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_orders PRIMARY KEY (id), 
    CONSTRAINT ck_orders_delivery_address_required CHECK (fulfillment_type != 'delivery' OR (delivery_address IS NOT NULL AND length(trim(delivery_address)) > 0)), 
    CONSTRAINT ck_orders_delivery_fee_valid CHECK (fulfillment_type = 'delivery' OR delivery_fee = 0), 
    CONSTRAINT ck_orders_delivery_fee_non_negative CHECK (delivery_fee >= 0), 
    CONSTRAINT ck_orders_discount_valid CHECK (discount >= 0 AND discount <= subtotal), 
    CONSTRAINT ck_orders_subtotal_non_negative CHECK (subtotal >= 0), 
    CONSTRAINT ck_orders_total_valid CHECK (total = subtotal + delivery_fee - discount), 
    CONSTRAINT fk_orders_restaurant_id_carts FOREIGN KEY(restaurant_id, cart_id) REFERENCES carts (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_orders_restaurant_id_customers FOREIGN KEY(restaurant_id, customer_id) REFERENCES customers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_orders_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_orders_cart_id UNIQUE (cart_id), 
    CONSTRAINT uq_orders_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_orders_restaurant_number UNIQUE (restaurant_id, order_number), 
    CONSTRAINT ck_orders_order_status CHECK (status IN ('pending', 'accepted', 'preparing', 'ready', 'dispatched', 'delivered', 'cancelled', 'rejected')), 
    CONSTRAINT ck_orders_sales_channel CHECK (sales_channel IN ('whatsapp', 'counter', 'phone', 'other')), 
    CONSTRAINT ck_orders_fulfillment_type CHECK (fulfillment_type IN ('delivery', 'pickup', 'dine_in'))
);

CREATE INDEX ix_orders_customer_id ON orders (customer_id);

CREATE INDEX ix_orders_restaurant_id ON orders (restaurant_id);

CREATE INDEX ix_orders_restaurant_status_created ON orders (restaurant_id, status, created_at);

CREATE TABLE product_modifier_groups (
    restaurant_id UUID NOT NULL, 
    product_id UUID NOT NULL, 
    group_id UUID NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_product_modifier_groups PRIMARY KEY (id), 
    CONSTRAINT fk_product_modifier_groups_restaurant_id_modifier_groups FOREIGN KEY(restaurant_id, group_id) REFERENCES modifier_groups (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_product_modifier_groups_restaurant_id_products FOREIGN KEY(restaurant_id, product_id) REFERENCES products (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_product_modifier_groups_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_product_modifier_group UNIQUE (restaurant_id, product_id, group_id)
);

CREATE INDEX ix_product_modifier_groups_group_id ON product_modifier_groups (group_id);

CREATE INDEX ix_product_modifier_groups_product_id ON product_modifier_groups (product_id);

CREATE INDEX ix_product_modifier_groups_restaurant_id ON product_modifier_groups (restaurant_id);

CREATE TABLE cart_item_modifiers (
    restaurant_id UUID NOT NULL, 
    cart_item_id UUID NOT NULL, 
    modifier_id UUID NOT NULL, 
    quantity INTEGER DEFAULT '1' NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_cart_item_modifiers PRIMARY KEY (id), 
    CONSTRAINT ck_cart_item_modifiers_quantity_positive CHECK (quantity > 0), 
    CONSTRAINT fk_cart_item_modifiers_restaurant_id_cart_items FOREIGN KEY(restaurant_id, cart_item_id) REFERENCES cart_items (restaurant_id, id) ON DELETE CASCADE, 
    CONSTRAINT fk_cart_item_modifiers_restaurant_id_modifiers FOREIGN KEY(restaurant_id, modifier_id) REFERENCES modifiers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_cart_item_modifier UNIQUE (restaurant_id, cart_item_id, modifier_id)
);

CREATE INDEX ix_cart_item_modifiers_cart_item_id ON cart_item_modifiers (cart_item_id);

CREATE INDEX ix_cart_item_modifiers_modifier_id ON cart_item_modifiers (modifier_id);

CREATE TABLE message_events (
    restaurant_id UUID NOT NULL, 
    conversation_id UUID, 
    provider_message_id VARCHAR(255) NOT NULL, 
    sender_phone VARCHAR(20) NOT NULL, 
    message_type VARCHAR(11) NOT NULL, 
    payload JSONB NOT NULL, 
    status VARCHAR(11) DEFAULT 'pending' NOT NULL, 
    attempts INTEGER DEFAULT '0' NOT NULL, 
    provider_timestamp TIMESTAMP WITH TIME ZONE, 
    processed_at TIMESTAMP WITH TIME ZONE, 
    last_error TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_message_events PRIMARY KEY (id), 
    CONSTRAINT ck_message_events_attempts_non_negative CHECK (attempts >= 0), 
    CONSTRAINT fk_message_events_restaurant_id_conversation_sessions FOREIGN KEY(restaurant_id, conversation_id) REFERENCES conversation_sessions (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_message_events_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_message_events_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_message_events_provider_id UNIQUE (restaurant_id, provider_message_id), 
    CONSTRAINT ck_message_events_message_type CHECK (message_type IN ('text', 'interactive', 'button', 'image', 'document', 'audio', 'video', 'location', 'contacts', 'sticker', 'unknown')), 
    CONSTRAINT ck_message_events_message_event_status CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'dead_letter'))
);

CREATE INDEX ix_message_events_conversation_id ON message_events (conversation_id);

CREATE INDEX ix_message_events_restaurant_id ON message_events (restaurant_id);

CREATE INDEX ix_message_events_sender_phone ON message_events (sender_phone);

CREATE INDEX ix_message_events_status_created ON message_events (status, created_at);

CREATE TABLE order_items (
    restaurant_id UUID NOT NULL, 
    order_id UUID NOT NULL, 
    product_id UUID NOT NULL, 
    product_name VARCHAR(150) NOT NULL, 
    quantity INTEGER NOT NULL, 
    unit_price NUMERIC(14, 2) NOT NULL, 
    modifiers_total NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
    line_total NUMERIC(14, 2) NOT NULL, 
    notes TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_order_items PRIMARY KEY (id), 
    CONSTRAINT ck_order_items_line_total_valid CHECK (line_total = (unit_price + modifiers_total) * quantity), 
    CONSTRAINT ck_order_items_modifiers_total_non_negative CHECK (modifiers_total >= 0), 
    CONSTRAINT ck_order_items_quantity_positive CHECK (quantity > 0), 
    CONSTRAINT ck_order_items_unit_price_non_negative CHECK (unit_price >= 0), 
    CONSTRAINT fk_order_items_restaurant_id_orders FOREIGN KEY(restaurant_id, order_id) REFERENCES orders (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_order_items_restaurant_id_products FOREIGN KEY(restaurant_id, product_id) REFERENCES products (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_order_items_restaurant_id UNIQUE (restaurant_id, id)
);

CREATE INDEX ix_order_items_order_id ON order_items (order_id);

CREATE INDEX ix_order_items_product_id ON order_items (product_id);

CREATE TABLE order_status_history (
    restaurant_id UUID NOT NULL, 
    order_id UUID NOT NULL, 
    previous_status VARCHAR(10), 
    new_status VARCHAR(10) NOT NULL, 
    changed_by_user_id UUID, 
    actor_type VARCHAR(30) NOT NULL, 
    source VARCHAR(30) NOT NULL, 
    reason TEXT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_order_status_history PRIMARY KEY (id), 
    CONSTRAINT ck_order_status_history_actor_user_valid CHECK ((actor_type = 'staff' AND changed_by_user_id IS NOT NULL) OR (actor_type != 'staff' AND changed_by_user_id IS NULL)), 
    CONSTRAINT ck_order_status_history_actor_type_valid CHECK (actor_type IN ('customer', 'staff', 'system')), 
    CONSTRAINT ck_order_status_history_status_changed CHECK (previous_status IS NULL OR previous_status != new_status), 
    CONSTRAINT fk_order_status_history_restaurant_id_users FOREIGN KEY(restaurant_id, changed_by_user_id) REFERENCES users (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_order_status_history_restaurant_id_orders FOREIGN KEY(restaurant_id, order_id) REFERENCES orders (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT ck_order_status_history_history_previous_status CHECK (previous_status IN ('pending', 'accepted', 'preparing', 'ready', 'dispatched', 'delivered', 'cancelled', 'rejected')), 
    CONSTRAINT ck_order_status_history_history_new_status CHECK (new_status IN ('pending', 'accepted', 'preparing', 'ready', 'dispatched', 'delivered', 'cancelled', 'rejected'))
);

CREATE INDEX ix_order_history_order_created ON order_status_history (order_id, created_at);

CREATE TABLE payments (
    restaurant_id UUID NOT NULL, 
    order_id UUID NOT NULL, 
    payment_method_id UUID NOT NULL, 
    amount NUMERIC(14, 2) NOT NULL, 
    received_amount NUMERIC(14, 2), 
    change_amount NUMERIC(14, 2) DEFAULT '0' NOT NULL, 
    currency VARCHAR(3) DEFAULT 'COP' NOT NULL, 
    status VARCHAR(18) DEFAULT 'pending' NOT NULL, 
    transaction_reference VARCHAR(150), 
    receipt_reference TEXT, 
    idempotency_key VARCHAR(150) NOT NULL, 
    confirmed_by_user_id UUID, 
    confirmed_at TIMESTAMP WITH TIME ZONE, 
    failure_reason TEXT, 
    notes TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_payments PRIMARY KEY (id), 
    CONSTRAINT ck_payments_confirmation_required CHECK (status NOT IN ('confirmed', 'refunded', 'partially_refunded') OR (confirmed_at IS NOT NULL AND confirmed_by_user_id IS NOT NULL)), 
    CONSTRAINT ck_payments_change_amount_valid CHECK ((received_amount IS NULL AND change_amount = 0) OR (received_amount IS NOT NULL AND change_amount = received_amount - amount)), 
    CONSTRAINT ck_payments_amount_positive CHECK (amount > 0), 
    CONSTRAINT ck_payments_change_amount_non_negative CHECK (change_amount >= 0), 
    CONSTRAINT ck_payments_received_amount_valid CHECK (received_amount IS NULL OR received_amount >= amount), 
    CONSTRAINT fk_payments_restaurant_id_users FOREIGN KEY(restaurant_id, confirmed_by_user_id) REFERENCES users (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_payments_restaurant_id_orders FOREIGN KEY(restaurant_id, order_id) REFERENCES orders (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_payments_restaurant_id_payment_methods FOREIGN KEY(restaurant_id, payment_method_id) REFERENCES payment_methods (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payments_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_payments_idempotency_key UNIQUE (restaurant_id, idempotency_key), 
    CONSTRAINT ck_payments_payment_status CHECK (status IN ('pending', 'confirmed', 'failed', 'refunded', 'partially_refunded'))
);

CREATE INDEX ix_payments_order_id ON payments (order_id);

CREATE INDEX ix_payments_payment_method_id ON payments (payment_method_id);

CREATE INDEX ix_payments_restaurant_status ON payments (restaurant_id, status);

CREATE TABLE automation_events (
    restaurant_id UUID NOT NULL, 
    message_event_id UUID, 
    event_type VARCHAR(100) NOT NULL, 
    aggregate_type VARCHAR(50), 
    aggregate_id UUID, 
    payload JSONB DEFAULT '{}'::jsonb NOT NULL, 
    idempotency_key VARCHAR(150) NOT NULL, 
    status VARCHAR(11) DEFAULT 'pending' NOT NULL, 
    attempts INTEGER DEFAULT '0' NOT NULL, 
    max_attempts INTEGER DEFAULT '5' NOT NULL, 
    available_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    locked_at TIMESTAMP WITH TIME ZONE, 
    locked_by VARCHAR(100), 
    lock_token UUID, 
    processed_at TIMESTAMP WITH TIME ZONE, 
    last_error TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_automation_events PRIMARY KEY (id), 
    CONSTRAINT ck_automation_events_attempts_non_negative CHECK (attempts >= 0), 
    CONSTRAINT ck_automation_events_max_attempts_positive CHECK (max_attempts > 0), 
    CONSTRAINT fk_automation_events_restaurant_id_message_events FOREIGN KEY(restaurant_id, message_event_id) REFERENCES message_events (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_automation_events_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_automation_events_restaurant_id UNIQUE (restaurant_id, id), 
    CONSTRAINT uq_automation_events_idempotency UNIQUE (restaurant_id, idempotency_key), 
    CONSTRAINT ck_automation_events_automation_event_status CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'dead_letter'))
);

CREATE INDEX ix_automation_events_message_event_id ON automation_events (message_event_id);

CREATE INDEX ix_automation_events_pending ON automation_events (status, available_at);

CREATE INDEX ix_automation_events_restaurant_id ON automation_events (restaurant_id);

CREATE TABLE order_item_modifiers (
    restaurant_id UUID NOT NULL, 
    order_item_id UUID NOT NULL, 
    modifier_id UUID NOT NULL, 
    modifier_name VARCHAR(100) NOT NULL, 
    quantity INTEGER NOT NULL, 
    unit_price NUMERIC(14, 2) NOT NULL, 
    line_total NUMERIC(14, 2) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_order_item_modifiers PRIMARY KEY (id), 
    CONSTRAINT ck_order_item_modifiers_line_total_valid CHECK (line_total = unit_price * quantity), 
    CONSTRAINT ck_order_item_modifiers_quantity_positive CHECK (quantity > 0), 
    CONSTRAINT ck_order_item_modifiers_unit_price_non_negative CHECK (unit_price >= 0), 
    CONSTRAINT fk_order_item_modifiers_restaurant_id_modifiers FOREIGN KEY(restaurant_id, modifier_id) REFERENCES modifiers (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_order_item_modifiers_restaurant_id_order_items FOREIGN KEY(restaurant_id, order_item_id) REFERENCES order_items (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_order_item_modifier UNIQUE (restaurant_id, order_item_id, modifier_id)
);

CREATE INDEX ix_order_item_modifiers_modifier_id ON order_item_modifiers (modifier_id);

CREATE INDEX ix_order_item_modifiers_order_item_id ON order_item_modifiers (order_item_id);

CREATE TABLE payment_refunds (
    restaurant_id UUID NOT NULL, 
    payment_id UUID NOT NULL, 
    authorized_by_user_id UUID NOT NULL, 
    amount NUMERIC(14, 2) NOT NULL, 
    status VARCHAR(9) DEFAULT 'pending' NOT NULL, 
    reason TEXT NOT NULL, 
    transaction_reference VARCHAR(150), 
    idempotency_key VARCHAR(150) NOT NULL, 
    confirmed_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_payment_refunds PRIMARY KEY (id), 
    CONSTRAINT ck_payment_refunds_confirmation_required CHECK (status != 'confirmed' OR confirmed_at IS NOT NULL), 
    CONSTRAINT ck_payment_refunds_amount_positive CHECK (amount > 0), 
    CONSTRAINT fk_payment_refunds_restaurant_id_users FOREIGN KEY(restaurant_id, authorized_by_user_id) REFERENCES users (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_payment_refunds_restaurant_id_payments FOREIGN KEY(restaurant_id, payment_id) REFERENCES payments (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payment_refunds_idempotency_key UNIQUE (restaurant_id, idempotency_key), 
    CONSTRAINT ck_payment_refunds_refund_status CHECK (status IN ('pending', 'confirmed', 'failed', 'cancelled'))
);

CREATE INDEX ix_payment_refunds_payment_id ON payment_refunds (payment_id);

CREATE TABLE notification_deliveries (
    restaurant_id UUID NOT NULL, 
    automation_event_id UUID, 
    order_id UUID, 
    notification_type VARCHAR(17) NOT NULL, 
    recipient_phone VARCHAR(20) NOT NULL, 
    provider_message_id VARCHAR(255), 
    idempotency_key VARCHAR(150) NOT NULL, 
    payload JSONB NOT NULL, 
    status VARCHAR(11) DEFAULT 'pending' NOT NULL, 
    attempts INTEGER DEFAULT '0' NOT NULL, 
    max_attempts INTEGER DEFAULT '5' NOT NULL, 
    next_retry_at TIMESTAMP WITH TIME ZONE, 
    locked_at TIMESTAMP WITH TIME ZONE, 
    lock_token UUID, 
    sent_at TIMESTAMP WITH TIME ZONE, 
    delivered_at TIMESTAMP WITH TIME ZONE, 
    read_at TIMESTAMP WITH TIME ZONE, 
    last_error TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_notification_deliveries PRIMARY KEY (id), 
    CONSTRAINT ck_notification_deliveries_attempts_non_negative CHECK (attempts >= 0), 
    CONSTRAINT ck_notification_deliveries_max_attempts_positive CHECK (max_attempts > 0), 
    CONSTRAINT fk_notification_deliveries_restaurant_id_automation_events FOREIGN KEY(restaurant_id, automation_event_id) REFERENCES automation_events (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_notification_deliveries_restaurant_id_orders FOREIGN KEY(restaurant_id, order_id) REFERENCES orders (restaurant_id, id) ON DELETE RESTRICT, 
    CONSTRAINT fk_notification_deliveries_restaurant_id_restaurants FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_notification_deliveries_idempotency UNIQUE (restaurant_id, idempotency_key), 
    CONSTRAINT uq_notification_deliveries_provider_id UNIQUE (restaurant_id, provider_message_id), 
    CONSTRAINT ck_notification_deliveries_notification_type CHECK (notification_type IN ('chatbot_response', 'order_created', 'order_accepted', 'order_preparing', 'order_ready', 'order_dispatched', 'order_delivered', 'order_cancelled', 'order_rejected', 'payment_confirmed', 'payment_rejected', 'kitchen_ticket', 'human_support', 'refund_requested', 'refund_confirmed')), 
    CONSTRAINT ck_notification_deliveries_notification_status CHECK (status IN ('pending', 'processing', 'sent', 'delivered', 'read', 'failed', 'dead_letter'))
);

CREATE INDEX ix_notification_deliveries_automation_event_id ON notification_deliveries (automation_event_id);

CREATE INDEX ix_notification_deliveries_order_id ON notification_deliveries (order_id);

CREATE INDEX ix_notification_deliveries_restaurant_id ON notification_deliveries (restaurant_id);

CREATE INDEX ix_notification_deliveries_status_retry ON notification_deliveries (status, next_retry_at);

INSERT INTO alembic_version (version_num) VALUES ('0001_initial_schema') RETURNING alembic_version.version_num;

COMMIT;

