-- Enable pgvector extension for storing embeddings
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Core table: one row per piece of extracted company knowledge
CREATE TABLE IF NOT EXISTS knowledge_units (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- What type of knowledge this is
    -- CONVENTION: "we always name test files *.test.ts"
    -- DECISION:   "we chose postgres over mysql because..."
    -- PROCESS:    "how we handle a production incident"
    -- POLICY:     "all PRs need 2 approvals before merge"
    type            VARCHAR(20) NOT NULL CHECK (type IN ('CONVENTION', 'DECISION', 'PROCESS', 'POLICY')),

    title           TEXT NOT NULL,          -- Short human-readable name
    body            TEXT NOT NULL,          -- Full structured markdown explanation

    -- How confident the LLM was in this extraction (0.0 to 1.0)
    -- Low confidence units surface for closer human review
    confidence      FLOAT NOT NULL DEFAULT 0.0,

    -- Where this knowledge came from
    source_type     VARCHAR(30) NOT NULL,   -- "github_pr", "notion", "slack"
    source_url      TEXT NOT NULL,          -- Direct link back to the source
    raw_source      TEXT NOT NULL,          -- Original text we extracted from

    -- Who authored the original source (GitHub username, Slack display name, etc.)
    -- Useful for knowing who to ask if the knowledge needs clarification
    author          TEXT NOT NULL DEFAULT 'unknown',

    -- Tags extracted by the LLM (e.g. ["authentication", "postgres", "error-handling"])
    entities        TEXT[] DEFAULT '{}',

    -- Which team/department this knowledge belongs to
    -- Drives the dashboard dropdown: IT/Tech, HR, Operations, Sales, General
    department      VARCHAR(50) NOT NULL DEFAULT 'IT/Tech',

    -- Approval workflow: DRAFT → APPROVED → PUBLISHED
    -- Agents only see PUBLISHED units. Humans review DRAFTs.
    status          VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
                    CHECK (status IN ('DRAFT', 'APPROVED', 'PUBLISHED', 'REJECTED')),

    -- 512-dim vector from Voyage AI voyage-3-lite
    -- Used for semantic search: "find knowledge about error handling"
    embedding       vector(512),

    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast semantic similarity search
CREATE INDEX IF NOT EXISTS knowledge_units_embedding_idx
    ON knowledge_units USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- Index for filtering by status (agents query WHERE status = 'PUBLISHED')
CREATE INDEX IF NOT EXISTS knowledge_units_status_idx
    ON knowledge_units (status);

-- Auto-update the updated_at timestamp on every row change
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER knowledge_units_updated_at
    BEFORE UPDATE ON knowledge_units
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
