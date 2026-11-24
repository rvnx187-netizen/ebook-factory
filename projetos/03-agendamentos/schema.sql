CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer TEXT NOT NULL CHECK(length(trim(customer)) >= 2),
    service TEXT NOT NULL CHECK(length(trim(service)) >= 2),
    starts_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','done','cancelled')),
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(starts_at)
);
