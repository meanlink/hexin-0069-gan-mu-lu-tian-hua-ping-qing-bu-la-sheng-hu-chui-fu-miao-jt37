-- Measured card book and tracing-ruler loans.
CREATE TABLE sag_cards (
    ref text PRIMARY KEY,
    position int NOT NULL UNIQUE CHECK (position >= 1),
    span_cm smallint NOT NULL CHECK (span_cm BETWEEN 80 AND 200),
    fabric_g smallint NOT NULL CHECK (fabric_g BETWEEN 50 AND 180),
    droop_mm numeric(6,2) NOT NULL CHECK (droop_mm BETWEEN 0 AND 200)
);
CREATE INDEX sag_cards_fabric ON sag_cards(fabric_g);

CREATE TABLE tracing_rulers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    marks jsonb NOT NULL,
    card_count smallint NOT NULL CHECK (card_count >= 24),
    source_digest char(64) NOT NULL UNIQUE,
    issued_by text NOT NULL REFERENCES users(username),
    issued_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE forecast_sessions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    span_code text NOT NULL REFERENCES painted_spans(code),
    opened_by text NOT NULL REFERENCES users(username),
    opened_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ruler_loans (
    session_id bigint PRIMARY KEY REFERENCES forecast_sessions(id),
    ruler_id bigint NOT NULL REFERENCES tracing_rulers(id),
    borrowed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ruler_loans_ruler ON ruler_loans(ruler_id);
CREATE INDEX forecast_sessions_span ON forecast_sessions(span_code, id);
