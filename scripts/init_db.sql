-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Create indexes for vector similarity search (run after Alembic migrations)
-- These are created here as post-migration hooks; Alembic handles the tables.

-- Index on incidents.embedding for cosine similarity search
-- CREATE INDEX IF NOT EXISTS idx_incidents_embedding
--     ON incidents USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

-- Index on evidence_items.embedding
-- CREATE INDEX IF NOT EXISTS idx_evidence_embedding
--     ON evidence_items USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

-- Index on past_incidents.embedding
-- CREATE INDEX IF NOT EXISTS idx_past_incidents_embedding
--     ON past_incidents USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

-- Uncomment the CREATE INDEX statements above after you have loaded
-- enough data (IVFFlat requires ~1000+ rows for effective indexing).
-- For HNSW (pgvector >= 0.5.0, better for smaller datasets):
-- CREATE INDEX IF NOT EXISTS idx_incidents_embedding
--     ON incidents USING hnsw (embedding vector_cosine_ops);
