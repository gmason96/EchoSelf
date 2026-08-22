"""commerce: orders, refunds, custody, webhook idempotency, public funnel"""

from alembic import op

revision = "0002_commerce"
down_revision = "0001_identity"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE orders (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        package varchar(40) DEFAULT 'four_sessions' NOT NULL,
        amount_cents integer NOT NULL,
        currency varchar(8) DEFAULT 'usd' NOT NULL,
        stripe_checkout_id varchar(120),
        stripe_payment_intent varchar(120),
        status varchar(30) DEFAULT 'pending' NOT NULL,
        livemode boolean DEFAULT false NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        paid_at timestamptz,
        CONSTRAINT pk_orders PRIMARY KEY (id),
        CONSTRAINT uq_orders_stripe_checkout_id UNIQUE (stripe_checkout_id),
        CONSTRAINT fk_orders_family_id_families FOREIGN KEY (family_id) REFERENCES families (id)
    );
    CREATE INDEX ix_orders_family_id ON orders (family_id);
    CREATE TABLE refunds (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        order_id uuid NOT NULL,
        amount_cents integer NOT NULL,
        policy_basis varchar(40) NOT NULL,
        reason text,
        stripe_refund_id varchar(120),
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_refunds PRIMARY KEY (id),
        CONSTRAINT fk_refunds_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_refunds_order_id_orders FOREIGN KEY (order_id) REFERENCES orders (id)
    );
    CREATE INDEX ix_refunds_family_id ON refunds (family_id);
    CREATE TABLE custody_subscriptions (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        status varchar(30) DEFAULT 'active' NOT NULL,
        stripe_subscription_id varchar(120),
        started_at timestamptz DEFAULT now() NOT NULL,
        renews_at timestamptz,
        CONSTRAINT pk_custody_subscriptions PRIMARY KEY (id),
        CONSTRAINT fk_custody_subscriptions_family_id_families FOREIGN KEY (family_id) REFERENCES families (id)
    );
    CREATE INDEX ix_custody_subscriptions_family_id ON custody_subscriptions (family_id);
    CREATE TABLE webhook_events (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        stripe_event_id varchar(120) NOT NULL,
        event_type varchar(80) NOT NULL,
        payload_hash varchar(80) NOT NULL,
        status varchar(30) NOT NULL,
        error text,
        received_at timestamptz DEFAULT now() NOT NULL,
        processed_at timestamptz,
        CONSTRAINT pk_webhook_events PRIMARY KEY (id),
        CONSTRAINT uq_webhook_events_stripe_event_id UNIQUE (stripe_event_id)
    );
    CREATE TABLE funnel_events (
        id bigserial NOT NULL,
        ts timestamptz DEFAULT now() NOT NULL,
        type varchar(40) NOT NULL,
        visitor_id varchar(64),
        path varchar(200),
        utm_source varchar(80),
        utm_medium varchar(80),
        utm_campaign varchar(80),
        utm_content varchar(80),
        meta jsonb,
        CONSTRAINT pk_funnel_events PRIMARY KEY (id)
    );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE funnel_events; DROP TABLE webhook_events; "
               "DROP TABLE custody_subscriptions; DROP TABLE refunds; DROP TABLE orders;")
