"""identity & tenancy roots: families, people, staff, magic_links"""

from alembic import op

revision = "0001_identity"
down_revision = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE families (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        name varchar(200) NOT NULL,
        status varchar(30) DEFAULT 'active' NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        memorialized_at timestamptz,
        deleted_at timestamptz,
        CONSTRAINT pk_families PRIMARY KEY (id)
    );
    CREATE TABLE people (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        role varchar(20) NOT NULL,
        display_name varchar(200) NOT NULL,
        preferred_name varchar(100),
        email varchar(320),
        phone varchar(40),
        timezone varchar(64) DEFAULT 'America/New_York' NOT NULL,
        hearing_notes text,
        topics_avoid text,
        wish_asked text,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_people PRIMARY KEY (id),
        CONSTRAINT fk_people_family_id_families FOREIGN KEY (family_id) REFERENCES families (id)
    );
    CREATE INDEX ix_people_family_id ON people (family_id);
    CREATE INDEX ix_people_email ON people (email);
    CREATE TABLE staff (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        email varchar(320) NOT NULL,
        display_name varchar(200) NOT NULL,
        password_hash text NOT NULL,
        is_active boolean DEFAULT true NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_staff PRIMARY KEY (id),
        CONSTRAINT uq_staff_email UNIQUE (email)
    );
    CREATE TABLE magic_links (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        person_id uuid NOT NULL,
        token_hash varchar(128) NOT NULL,
        purpose varchar(30) NOT NULL,
        expires_at timestamptz NOT NULL,
        used_at timestamptz,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_magic_links PRIMARY KEY (id),
        CONSTRAINT uq_magic_links_token_hash UNIQUE (token_hash),
        CONSTRAINT fk_magic_links_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_magic_links_person_id_people FOREIGN KEY (person_id) REFERENCES people (id)
    );
    CREATE INDEX ix_magic_links_family_id ON magic_links (family_id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE magic_links; DROP TABLE staff; DROP TABLE people; DROP TABLE families;")
