-- Phase 12: add SPSS to the tools catalogue (catalogue-only entry, external official site).
INSERT INTO tools (slug, name, category, summary, official_url, icon_key, sort_order, is_published)
SELECT 'spss', 'SPSS 统计分析', '数据分析',
       '经典统计分析软件，覆盖描述统计、信度效度、t/F/卡方检验、相关与回归；适合问卷与实验数据的规范分析。MathHub 的「数据分析」模块提供 SPSS 风格的在线自动分析。',
       'https://www.ibm.com/products/spss-statistics', NULL, 50, TRUE
WHERE NOT EXISTS (SELECT 1 FROM tools WHERE slug = 'spss');
