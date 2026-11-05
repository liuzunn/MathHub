INSERT INTO competitions (slug,name,organizer,summary,official_url,status) VALUES
('cmcm','全国大学生数学建模竞赛','中国工业与应用数学学会','面向高校学生的数学建模竞赛。','https://www.mcm.edu.cn/','published'),
('mcm-icm','美国大学生数学建模竞赛','COMAP','以跨学科建模和英文论文为主要形式的国际竞赛。','https://www.comap.com/contests/mcm-icm','published');

INSERT INTO tools (slug,name,category,summary,official_url,icon_key,sort_order,is_published) VALUES
('python','Python','编程计算','用于数据分析、算法实现和科学计算。','https://www.python.org/','python',10,TRUE),
('zotero','Zotero','科研效率','文献收集、组织与引用管理工具。','https://www.zotero.org/','zotero',20,TRUE),
('latex','LaTeX','科研效率','用于高质量论文和技术文档排版。','https://www.latex-project.org/','latex',30,TRUE),
('mathematica','Mathematica','建模软件','符号计算、数值计算与可视化平台。','https://www.wolfram.com/mathematica/','wolfram-mathematica',40,TRUE);
