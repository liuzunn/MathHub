-- Feedback needs its own timestamp for teacher-facing recency ordering.
ALTER TABLE message_feedback
    ADD COLUMN created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP AFTER comment;
