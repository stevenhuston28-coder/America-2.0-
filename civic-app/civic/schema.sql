-- Database layout for the Fargo civic stack.
-- SQLite creates this file on first run (see `flask init-db`).

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    full_name       TEXT NOT NULL,
    street_address  TEXT NOT NULL,
    neighborhood    TEXT NOT NULL DEFAULT '',
    -- resident | moderator | staff | admin
    role            TEXT NOT NULL DEFAULT 'resident',
    -- pending | verified | rejected
    status          TEXT NOT NULL DEFAULT 'pending',
    verified_by     INTEGER REFERENCES users(id),
    verified_at     TEXT,
    verification_note TEXT NOT NULL DEFAULT '',
    wants_digest_email INTEGER NOT NULL DEFAULT 1,
    last_digest_on  TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Forum posts and replies. Every one waits for a moderator.
CREATE TABLE IF NOT EXISTS posts (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    parent_id       INTEGER REFERENCES posts(id),
    title           TEXT NOT NULL DEFAULT '',
    body            TEXT NOT NULL,
    -- pending | approved | rejected
    status          TEXT NOT NULL DEFAULT 'pending',
    reviewed_by     INTEGER REFERENCES users(id),
    reviewed_at     TEXT,
    moderator_note  TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS news (
    id              INTEGER PRIMARY KEY,
    title           TEXT NOT NULL,
    summary         TEXT NOT NULL,
    source_name     TEXT NOT NULL DEFAULT '',
    source_url      TEXT NOT NULL DEFAULT '',
    author_id       INTEGER REFERENCES users(id),
    published_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Housing projects with a 21-day structured comment window.
CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    address         TEXT NOT NULL,
    permit_number   TEXT NOT NULL DEFAULT '',
    homes           INTEGER NOT NULL DEFAULT 0,
    description     TEXT NOT NULL,
    comment_opens   TEXT NOT NULL,   -- YYYY-MM-DD
    comment_closes  TEXT NOT NULL,   -- YYYY-MM-DD, opens + 21 days
    created_by      INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    -- The staff response, posted after the window closes.
    report_heard        TEXT NOT NULL DEFAULT '',
    report_changed      TEXT NOT NULL DEFAULT '',
    report_not_changed  TEXT NOT NULL DEFAULT '',
    report_posted_at    TEXT,
    report_posted_by    INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS project_comments (
    id              INTEGER PRIMARY KEY,
    project_id      INTEGER NOT NULL REFERENCES projects(id),
    user_id         INTEGER NOT NULL REFERENCES users(id),
    -- support | oppose | mixed
    stance          TEXT NOT NULL,
    topics          TEXT NOT NULL DEFAULT '',  -- comma-separated
    concern         TEXT NOT NULL DEFAULT '',
    suggestion      TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'pending',
    reviewed_by     INTEGER REFERENCES users(id),
    reviewed_at     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (project_id, user_id)
);

-- Permits loaded from the City of Fargo CSV exports.
CREATE TABLE IF NOT EXISTS permits (
    id              INTEGER PRIMARY KEY,
    permit_number   TEXT NOT NULL,
    -- issued | review  (which export it came from)
    source          TEXT NOT NULL,
    permit_type     TEXT NOT NULL DEFAULT '',
    address         TEXT NOT NULL DEFAULT '',
    description     TEXT NOT NULL DEFAULT '',
    homes           INTEGER NOT NULL DEFAULT 0,
    applied_on      TEXT,            -- YYYY-MM-DD
    applied_is_estimate INTEGER NOT NULL DEFAULT 0,
    issued_on       TEXT,            -- YYYY-MM-DD, empty while still open
    review_status   TEXT NOT NULL DEFAULT '',
    imported_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (permit_number, source)
);

CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status, created_at);
CREATE INDEX IF NOT EXISTS idx_comments_project ON project_comments(project_id, status);
CREATE INDEX IF NOT EXISTS idx_permits_source ON permits(source, issued_on);

-- Site settings that admins can change from the website.
CREATE TABLE IF NOT EXISTS settings (
    key             TEXT PRIMARY KEY,
    value           TEXT NOT NULL DEFAULT ''
);

-- Invite codes, e.g. for the founding members of a pilot neighborhood.
CREATE TABLE IF NOT EXISTS invites (
    id              INTEGER PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,
    label           TEXT NOT NULL DEFAULT '',
    founding        INTEGER NOT NULL DEFAULT 0,
    max_uses        INTEGER NOT NULL DEFAULT 1,
    uses            INTEGER NOT NULL DEFAULT 0,
    created_by      INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Public corrections to news items. Never deleted, always shown.
CREATE TABLE IF NOT EXISTS corrections (
    id              INTEGER PRIMARY KEY,
    news_id         INTEGER NOT NULL REFERENCES news(id),
    body            TEXT NOT NULL,
    author_id       INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Local groups: block clubs, congregations, teams, volunteer crews.
CREATE TABLE IF NOT EXISTS groups (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL DEFAULT 'other',
    description     TEXT NOT NULL,
    meets           TEXT NOT NULL DEFAULT '',
    contact         TEXT NOT NULL DEFAULT '',
    created_by      INTEGER REFERENCES users(id),
    status          TEXT NOT NULL DEFAULT 'pending',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id        INTEGER NOT NULL REFERENCES groups(id),
    user_id         INTEGER NOT NULL REFERENCES users(id),
    joined_at       TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (group_id, user_id)
);

-- In-person gatherings. Face to face is where trust gets built.
CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL,
    starts_at       TEXT NOT NULL,   -- YYYY-MM-DDTHH:MM, local time
    location        TEXT NOT NULL,
    group_id        INTEGER REFERENCES groups(id),
    created_by      INTEGER REFERENCES users(id),
    status          TEXT NOT NULL DEFAULT 'pending',
    reviewed_by     INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rsvps (
    event_id        INTEGER NOT NULL REFERENCES events(id),
    user_id         INTEGER NOT NULL REFERENCES users(id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (event_id, user_id)
);

-- Questions residents ask the city, answered in public against a clock.
CREATE TABLE IF NOT EXISTS questions (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    topic           TEXT NOT NULL DEFAULT 'other',
    title           TEXT NOT NULL,
    body            TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',  -- pending | open | rejected | answered
    approved_at     TEXT,
    answer          TEXT NOT NULL DEFAULT '',
    answered_by     INTEGER REFERENCES users(id),
    answered_at     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Notes between neighbors from the directory. Moderated like posts.
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY,
    sender_id       INTEGER NOT NULL REFERENCES users(id),
    recipient_id    INTEGER NOT NULL REFERENCES users(id),
    body            TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    read_at         TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Failed sign-in attempts, to slow down password guessing.
CREATE TABLE IF NOT EXISTS login_failures (
    id              INTEGER PRIMARY KEY,
    email           TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures(email, created_at);
