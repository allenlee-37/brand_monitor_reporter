-- ============================================================
-- Innisfree Brand Monitor — Initial Schema
-- ============================================================

-- mentions: raw collected posts/comments
CREATE TABLE IF NOT EXISTS mentions (
    id           BIGSERIAL PRIMARY KEY,
    platform     TEXT        NOT NULL CHECK (platform IN ('instagram', 'twitter', 'naver')),
    content      TEXT        NOT NULL,
    author       TEXT        NOT NULL DEFAULT 'unknown',
    url          TEXT        NOT NULL,
    likes        INTEGER     NOT NULL DEFAULT 0,
    comments     INTEGER     NOT NULL DEFAULT 0,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    raw_json     JSONB       NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_mentions_platform ON mentions (platform);
CREATE INDEX IF NOT EXISTS idx_mentions_collected_at ON mentions (collected_at DESC);
CREATE INDEX IF NOT EXISTS idx_mentions_url ON mentions (url);

-- Composite index for duplicate detection (url + day)
CREATE INDEX IF NOT EXISTS idx_mentions_url_date
    ON mentions (url, DATE(collected_at));


-- sentiment_results: one-to-one with mentions
CREATE TABLE IF NOT EXISTS sentiment_results (
    id          BIGSERIAL PRIMARY KEY,
    mention_id  BIGINT      NOT NULL REFERENCES mentions(id) ON DELETE CASCADE,
    score       NUMERIC(4,3) NOT NULL CHECK (score BETWEEN -1 AND 1),
    label       TEXT         NOT NULL CHECK (label IN ('positive', 'negative', 'neutral')),
    keywords    TEXT[]       NOT NULL DEFAULT '{}',
    summary     TEXT         NOT NULL DEFAULT '',
    analyzed_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    UNIQUE (mention_id)
);

CREATE INDEX IF NOT EXISTS idx_sentiment_label ON sentiment_results (label);
CREATE INDEX IF NOT EXISTS idx_sentiment_analyzed_at ON sentiment_results (analyzed_at DESC);
CREATE INDEX IF NOT EXISTS idx_sentiment_score ON sentiment_results (score);


-- ── RPC: get_unanalyzed_mentions ──────────────────────────────────────────────
CREATE OR REPLACE FUNCTION get_unanalyzed_mentions(p_limit INTEGER DEFAULT 200)
RETURNS TABLE (
    id           BIGINT,
    platform     TEXT,
    content      TEXT,
    author       TEXT,
    url          TEXT,
    collected_at TIMESTAMPTZ
)
LANGUAGE sql STABLE AS $$
    SELECT m.id, m.platform, m.content, m.author, m.url, m.collected_at
    FROM   mentions m
    WHERE  NOT EXISTS (
               SELECT 1 FROM sentiment_results sr WHERE sr.mention_id = m.id
           )
    ORDER  BY m.collected_at DESC
    LIMIT  p_limit;
$$;


-- ── RPC: get_sentiment_stats ──────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION get_sentiment_stats(p_since TIMESTAMPTZ)
RETURNS TABLE (
    total_mentions BIGINT,
    positive_count BIGINT,
    negative_count BIGINT,
    neutral_count  BIGINT,
    avg_score      NUMERIC
)
LANGUAGE sql STABLE AS $$
    SELECT
        COUNT(*)                                                            AS total_mentions,
        COUNT(*) FILTER (WHERE sr.label = 'positive')                      AS positive_count,
        COUNT(*) FILTER (WHERE sr.label = 'negative')                      AS negative_count,
        COUNT(*) FILTER (WHERE sr.label = 'neutral')                       AS neutral_count,
        ROUND(AVG(sr.score)::NUMERIC, 3)                                   AS avg_score
    FROM mentions m
    JOIN sentiment_results sr ON sr.mention_id = m.id
    WHERE m.collected_at >= p_since;
$$;


-- ── Row Level Security (optional, recommended) ────────────────────────────────
ALTER TABLE mentions         ENABLE ROW LEVEL SECURITY;
ALTER TABLE sentiment_results ENABLE ROW LEVEL SECURITY;

-- Service role bypasses RLS automatically; add policies as needed.
