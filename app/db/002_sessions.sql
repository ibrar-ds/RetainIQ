CREATE TABLE sessions (
    token_digest TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
) STRICT;
CREATE INDEX sessions_user ON sessions(user_id);
CREATE TRIGGER revoke_sessions AFTER UPDATE OF role, active, password_hash, session_version ON users
WHEN OLD.role <> NEW.role OR OLD.active <> NEW.active
  OR OLD.password_hash <> NEW.password_hash OR OLD.session_version <> NEW.session_version
BEGIN
    DELETE FROM sessions WHERE user_id = NEW.id;
    INSERT INTO audit_events(action,details) VALUES ('sessions_revoked','account=' || NEW.id);
END;
