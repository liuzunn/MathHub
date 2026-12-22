-- Phase 12: keep the competition catalogue current for the last three years (2024, 2025, 2026).
-- Existing 2024/2025 entries are preserved; only missing years are filled. 2026 rows are
-- explicitly marked as awaiting problem/paper files instead of inventing titles.

-- 2026 problem entry for every published competition.
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT c.id, 'problem', CONCAT('2026 年 ', c.name, ' 赛题（题目与资料待归档）'), 2026, 'public'
FROM competitions c
WHERE c.status = 'published'
  AND NOT EXISTS (SELECT 1 FROM competition_items ci
                  WHERE ci.competition_id = c.id AND ci.year = 2026 AND ci.item_type = 'problem');

-- Fill missing 2025 problem entries (MCM/ICM, CUMCM and MathorCup already have one).
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT c.id, 'problem', CONCAT('2025 年 ', c.name, ' 赛题（题目与资料待归档）'), 2025, 'public'
FROM competitions c
WHERE c.status = 'published'
  AND NOT EXISTS (SELECT 1 FROM competition_items ci
                  WHERE ci.competition_id = c.id AND ci.year = 2025 AND ci.item_type = 'problem');

-- Fill missing 2024 problem entries (MCM/ICM and MathorCup only had paper rows).
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT c.id, 'problem', CONCAT('2024 年 ', c.name, ' 赛题（题目与资料待归档）'), 2024, 'public'
FROM competitions c
WHERE c.status = 'published'
  AND NOT EXISTS (SELECT 1 FROM competition_items ci
                  WHERE ci.competition_id = c.id AND ci.year = 2024 AND ci.item_type = 'problem');

-- 2026 outstanding-paper placeholders for the major competitions.
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT c.id, 'paper', CONCAT('2026 年 ', c.name, ' 优秀论文（待归档）'), 2026, 'public'
FROM competitions c
WHERE c.slug IN ('cmcm', 'mcm-icm', 'mathorcup', 'apmcm')
  AND NOT EXISTS (SELECT 1 FROM competition_items ci
                  WHERE ci.competition_id = c.id AND ci.year = 2026 AND ci.item_type = 'paper');
