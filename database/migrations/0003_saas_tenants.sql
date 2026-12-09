BEGIN;

-- Running upgrade 0002_payment_method_snapshot -> 0003_saas_tenants

CREATE TABLE tenants (
    id UUID NOT NULL,
    name VARCHAR(150) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    nit VARCHAR(30),
    email VARCHAR(150),
    phone VARCHAR(20),
    active BOOLEAN DEFAULT 'true' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_tenants PRIMARY KEY (id),
    CONSTRAINT uq_tenants_slug UNIQUE (slug)
);

ALTER TABLE restaurants ADD COLUMN tenant_id UUID;

CREATE INDEX ix_restaurants_tenant_id ON restaurants (tenant_id);

ALTER TABLE restaurants ADD CONSTRAINT fk_restaurants_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT;

INSERT INTO tenants (
                id,
                name,
                slug,
                nit,
                email,
                phone,
                active,
                created_at,
                updated_at
            )
            SELECT
                id,
                name,
                slug,
                nit,
                email,
                phone,
                active,
                created_at,
                updated_at
            FROM restaurants;

UPDATE restaurants
            SET tenant_id = id
            WHERE tenant_id IS NULL;

UPDATE alembic_version SET version_num='0003_saas_tenants' WHERE alembic_version.version_num = '0002_payment_method_snapshot';

COMMIT;
