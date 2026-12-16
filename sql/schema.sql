-- PostgreSQL schema. Source payloads are retained separately for audit/reprocessing.
CREATE TABLE IF NOT EXISTS raw_snapshots (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    source_url TEXT,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    http_status INTEGER,
    content_type TEXT,
    payload JSONB,
    payload_text TEXT,
    payload_sha256 TEXT,
    UNIQUE (source, payload_sha256)
);

CREATE TABLE IF NOT EXISTS horses (
    id BIGSERIAL PRIMARY KEY,
    source_horse_id TEXT UNIQUE,
    name TEXT NOT NULL,
    birth_year INTEGER,
    sex TEXT,
    sire_name TEXT,
    dam_name TEXT,
    damsire_name TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS people (
    id BIGSERIAL PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('jockey','trainer','owner','breeder')),
    source_person_id TEXT,
    name TEXT NOT NULL,
    UNIQUE(role, source_person_id)
);

CREATE TABLE IF NOT EXISTS races (
    id BIGSERIAL PRIMARY KEY,
    source_race_id TEXT UNIQUE,
    race_date DATE NOT NULL,
    hippodrome TEXT NOT NULL,
    race_number INTEGER NOT NULL,
    race_type TEXT,
    distance_m INTEGER,
    surface TEXT,
    track_condition TEXT,
    class TEXT,
    weather TEXT,
    temperature_c NUMERIC(5,2),
    UNIQUE(race_date, hippodrome, race_number)
);

CREATE TABLE IF NOT EXISTS entries (
    id BIGSERIAL PRIMARY KEY,
    race_id BIGINT NOT NULL REFERENCES races(id) ON DELETE CASCADE,
    horse_id BIGINT NOT NULL REFERENCES horses(id),
    jockey_id BIGINT REFERENCES people(id),
    trainer_id BIGINT REFERENCES people(id),
    owner_id BIGINT REFERENCES people(id),
    carried_weight_kg NUMERIC(5,2),
    draw_number INTEGER,
    equipment TEXT,
    equipment_change TEXT,
    odds NUMERIC(10,3),
    agf NUMERIC(6,3),
    UNIQUE(race_id, horse_id)
);

CREATE TABLE IF NOT EXISTS results (
    id BIGSERIAL PRIMARY KEY,
    entry_id BIGINT NOT NULL UNIQUE REFERENCES entries(id) ON DELETE CASCADE,
    finish_position INTEGER,
    finish_time TEXT,
    margin TEXT,
    official_rating NUMERIC(7,2),
    result_status TEXT,
    prize_money NUMERIC(14,2)
);

CREATE TABLE IF NOT EXISTS workouts (
    id BIGSERIAL PRIMARY KEY,
    source_workout_id TEXT UNIQUE,
    horse_id BIGINT NOT NULL REFERENCES horses(id),
    workout_date DATE NOT NULL,
    location TEXT,
    surface TEXT,
    distance_m INTEGER,
    time_text TEXT,
    split_800 TEXT,
    split_600 TEXT,
    split_400 TEXT,
    rider TEXT,
    notes TEXT,
    raw_snapshot_id BIGINT REFERENCES raw_snapshots(id)
);

CREATE TABLE IF NOT EXISTS data_issues (
    id BIGSERIAL PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_key TEXT,
    issue_code TEXT NOT NULL,
    details JSONB,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_races_date_track ON races(race_date, hippodrome);
CREATE INDEX IF NOT EXISTS idx_entries_horse ON entries(horse_id);
CREATE INDEX IF NOT EXISTS idx_workouts_horse_date ON workouts(horse_id, workout_date DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_source_date ON raw_snapshots(source, fetched_at DESC);


-- Search-page historical winners are normalized separately because TJK's
-- race-query grid is a winner-level archive, not a complete starters table.
CREATE TABLE IF NOT EXISTS race_winners (
    id BIGSERIAL PRIMARY KEY,
    race_date DATE NOT NULL,
    hippodrome TEXT NOT NULL,
    race_number INTEGER NOT NULL,
    age_group TEXT,
    race_type TEXT,
    distance_m INTEGER,
    surface TEXT,
    carried_weight_kg NUMERIC(5,2),
    pedigree TEXT,
    prize_money NUMERIC(14,2),
    winner_name TEXT NOT NULL,
    winner_age_sex TEXT,
    winning_time TEXT,
    handicap_rating NUMERIC(7,2),
    source_snapshot_id BIGINT REFERENCES raw_snapshots(id),
    UNIQUE(race_date, hippodrome, race_number)
);
CREATE INDEX IF NOT EXISTS idx_race_winners_date ON race_winners(race_date DESC);
CREATE INDEX IF NOT EXISTS idx_race_winners_horse ON race_winners(winner_name);
CREATE INDEX IF NOT EXISTS idx_race_winners_track_surface ON race_winners(hippodrome, surface, distance_m);
