CREATE TABLE contact_messages (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    email TEXT NOT NULL CHECK(length(email) BETWEEN 3 AND 254),
    subject TEXT NOT NULL CHECK(length(subject) BETWEEN 1 AND 120),
    body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 2000),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
