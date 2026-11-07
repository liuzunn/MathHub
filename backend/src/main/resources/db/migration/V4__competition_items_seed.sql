-- Competition problem and paper catalogue entries.
-- Seeded entries carry no attachment yet; the detail page labels them as catalogue-only.
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 年 A 题：烟幕干扰弹的投放策略', 2025, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 年 B 题：碳化硅外延层厚度的确定', 2025, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 年 C 题：NIPT 的时点选择与胎儿的异常判定', 2025, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'paper', '2024 年 A 题优秀论文：板凳龙闹元宵的路径优化', 2024, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年 B 题：生产过程中的决策问题', 2024, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年 C 题：农作物的种植策略', 2024, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'paper', '2023 年 B 题优秀论文：多波束测线问题的几何建模', 2023, 'public' FROM competitions WHERE slug = 'cmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2023 年 C 题：蔬菜类商品的自动定价与补货决策', 2023, 'public' FROM competitions WHERE slug = 'cmcm';

INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 MCM Problem A（英文赛题）', 2025, 'public' FROM competitions WHERE slug = 'mcm-icm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 ICM Problem D（英文赛题）', 2025, 'public' FROM competitions WHERE slug = 'mcm-icm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'paper', '2024 MCM 优秀论文选编（Outstanding）', 2024, 'public' FROM competitions WHERE slug = 'mcm-icm';

INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 年 MathorCup 赛题 A', 2025, 'public' FROM competitions WHERE slug = 'mathorcup';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2025 年 MathorCup 赛题 B', 2025, 'public' FROM competitions WHERE slug = 'mathorcup';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'paper', '2024 年 MathorCup 优秀论文选编', 2024, 'public' FROM competitions WHERE slug = 'mathorcup';

INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年 APMCM 赛题 A', 2024, 'public' FROM competitions WHERE slug = 'apmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'paper', '2023 年 APMCM 优秀论文选编', 2023, 'public' FROM competitions WHERE slug = 'apmcm';

INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年“认证杯”数学中国数学建模网络挑战赛赛题', 2024, 'public' FROM competitions WHERE slug = 'tzmcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年“五一杯”五一数学建模竞赛赛题', 2024, 'public' FROM competitions WHERE slug = 'wuyi-mcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年东北三省数学建模联赛赛题', 2024, 'public' FROM competitions WHERE slug = 'dbss-mcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年“华数杯”全国大学生数学建模竞赛赛题', 2024, 'public' FROM competitions WHERE slug = 'huashu-mcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年“深圳杯”数学建模挑战赛赛题', 2024, 'public' FROM competitions WHERE slug = 'shenzhen-mcm';
INSERT INTO competition_items(competition_id, item_type, title, year, visibility)
SELECT id, 'problem', '2024 年“华为杯”中国研究生数学建模竞赛赛题', 2024, 'public' FROM competitions WHERE slug = 'huawei-mcm';
