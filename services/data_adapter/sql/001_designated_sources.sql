CREATE TABLE IF NOT EXISTS designated_law_article (
    document_id text NOT NULL,
    version_id text NOT NULL,
    article text NOT NULL,
    effective_date date NOT NULL,
    body_xml text NOT NULL,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    data_status text NOT NULL CHECK (data_status = 'observed'),
    PRIMARY KEY (document_id, version_id, article)
);

CREATE TABLE IF NOT EXISTS designated_sale_notice (
    house_manage_no text NOT NULL,
    pblanc_no text NOT NULL,
    house_name text,
    supply_address text,
    announcement_date date,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    data_status text NOT NULL CHECK (data_status = 'observed'),
    PRIMARY KEY (house_manage_no, pblanc_no)
);
