-- Apply to callharu_dev with the deployment account. The service only has DML permissions.
-- The collation is explicit because the database default differs from the application tables.
CREATE TABLE IF NOT EXISTS quality_writer (
    id TINYINT PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
INSERT IGNORE INTO quality_writer (id) VALUES (1);

-- One-time passes from the management pages (admin/quality_link.py). The service reads and deletes.
CREATE TABLE IF NOT EXISTS quality_tickets (
    id CHAR(64) PRIMARY KEY, login VARCHAR(64) NOT NULL, session VARCHAR(128) NOT NULL, expires BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS quality_runs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, ref VARCHAR(64) UNIQUE NOT NULL,
    created DATETIME DEFAULT CURRENT_TIMESTAMP, data LONGTEXT NOT NULL CHECK (JSON_VALID(data))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_synthesis (
    run_id BIGINT NOT NULL, engine VARCHAR(24) NOT NULL, pcm LONGBLOB NOT NULL,
    PRIMARY KEY (run_id,engine), FOREIGN KEY (run_id) REFERENCES quality_runs(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_recordings (
    run_id BIGINT PRIMARY KEY, pcm LONGBLOB NOT NULL, FOREIGN KEY (run_id) REFERENCES quality_runs(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_improvements (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, run_id BIGINT NOT NULL,
    created DATETIME DEFAULT CURRENT_TIMESTAMP, stage VARCHAR(64) NOT NULL, `change` TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES quality_runs(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS quality_mic_candidates (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, sector VARCHAR(64) NOT NULL, word VARCHAR(128) NOT NULL,
    hits INT NOT NULL DEFAULT 1, zip_hits INT NOT NULL, sense_hits INT NOT NULL,
    first_seen DATETIME DEFAULT CURRENT_TIMESTAMP, last_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
    state VARCHAR(24) NOT NULL DEFAULT 'pending', term VARCHAR(128), version INT NOT NULL DEFAULT 0,
    UNIQUE(sector,word), UNIQUE(sector,term)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_mic_defaults (
    sector VARCHAR(64) NOT NULL, original VARCHAR(128) NOT NULL, term VARCHAR(128),
    version INT NOT NULL, PRIMARY KEY(sector,original)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_mic_manual (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, sector VARCHAR(64) NOT NULL, term VARCHAR(128) NOT NULL,
    version INT NOT NULL DEFAULT 0, UNIQUE(sector,term)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_mic_edits (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, sector VARCHAR(64) NOT NULL, word VARCHAR(128) NOT NULL,
    action VARCHAR(24) NOT NULL, term VARCHAR(128), reviewer VARCHAR(64) NOT NULL,
    created DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_mic_reviews (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, candidate BIGINT NOT NULL, action VARCHAR(24) NOT NULL,
    term VARCHAR(128), reviewer VARCHAR(64) NOT NULL, created DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (candidate) REFERENCES quality_mic_candidates(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS quality_fixed_daily (
    day DATE, sector VARCHAR(64), kind VARCHAR(32), n BIGINT NOT NULL,
    PRIMARY KEY(day,sector,kind)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_fixed_questions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY, sector VARCHAR(64) NOT NULL, norm VARCHAR(128) NOT NULL,
    question TEXT NOT NULL, hits BIGINT NOT NULL DEFAULT 1, first_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen DATETIME DEFAULT CURRENT_TIMESTAMP, state VARCHAR(24) NOT NULL DEFAULT 'pending',
    answer_id VARCHAR(128), reviewed DATETIME, revision INT NOT NULL DEFAULT 0,
    UNIQUE(sector,norm), INDEX fixed_review_order(sector,state,hits DESC,last_seen DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_fixed_answers (
    sector VARCHAR(64), id VARCHAR(128), version VARCHAR(64), data LONGTEXT, pcm LONGBLOB,
    PRIMARY KEY(sector,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_s01_base_audio (
    sector VARCHAR(64), id VARCHAR(128), text TEXT, pcm LONGBLOB, PRIMARY KEY(sector,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_fixed_counts (
    sector VARCHAR(64), id VARCHAR(128), hits BIGINT, elapsed BIGINT, PRIMARY KEY(sector,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_s01_templates (
    sector VARCHAR(64) PRIMARY KEY, revision VARCHAR(64) NOT NULL, data LONGTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_s01_shops (
    sector VARCHAR(64), shop VARCHAR(128), revision VARCHAR(64) NOT NULL, name VARCHAR(128) NOT NULL,
    facts LONGTEXT NOT NULL, PRIMARY KEY(sector,shop), UNIQUE(sector,name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
CREATE TABLE IF NOT EXISTS quality_s01_clips (
    sector VARCHAR(64), shop VARCHAR(128), item VARCHAR(128), text TEXT NOT NULL, pcm LONGBLOB NOT NULL,
    PRIMARY KEY(sector,shop,item)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
