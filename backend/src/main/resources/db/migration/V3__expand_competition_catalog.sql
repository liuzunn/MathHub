-- Additional math-modeling competitions beyond CUMCM and MCM/ICM.
-- Only stable, publicly reachable official sites are stored; competitions whose
-- notices are published per-year by rotating hosts keep official_url NULL.
INSERT INTO competitions (slug,name,organizer,summary,official_url,status) VALUES
('mathorcup','MathorCup 数学应用挑战赛（“妈妈杯”）','中国优选法统筹法与经济数学研究会','原名 MathorCup 高校数学建模挑战赛，题目多来自企业实际问题，每年设挑战赛与大数据竞赛。','http://www.mathorcup.org/','published'),
('apmcm','亚太地区大学生数学建模竞赛（APMCM）','中国国际科技促进会物联网工作委员会、北京图象图形学学会','面向亚太地区大学生的国际性数学建模竞赛，每年约万支队伍、三万余名选手参赛。','https://www.apmcm.org/','published'),
('tzmcm','“认证杯”数学中国数学建模网络挑战赛','数学中国','数学中国主办的全国性网络建模挑战赛，分阶段进行，常作为国赛前的实战演练。','http://www.tzmcm.cn/','published'),
('wuyi-mcm','“五一杯”五一数学建模竞赛','中国矿业大学、江苏省工业与应用数学学会','每年五一假期举行的 72 小时通讯赛，是国赛前常见的热身赛事。','https://51mcm.cumt.edu.cn/','published'),
('dbss-mcm','东北三省数学建模联赛','东北三省数学建模联赛组委会（三省高校轮值承办）','面向辽宁、吉林、黑龙江高校学生的省级联赛，通常由轮值高校发布当年通知。',NULL,'published'),
('huashu-mcm','“华数杯”全国大学生数学建模竞赛','“华数杯”全国大学生数学建模竞赛组委会','每年暑期举行的全国性数学建模竞赛，以 72 小时限时建模与论文写作为主要形式。',NULL,'published'),
('shenzhen-mcm','“深圳杯”数学建模挑战赛','深圳市科学技术协会','面向高校学生的数学建模挑战赛，赛题强调与实际应用场景结合。',NULL,'published'),
('huawei-mcm','“华为杯”中国研究生数学建模竞赛','中国学位与研究生教育学会、中国科协青少年科技中心','中国研究生创新实践系列大赛之一，面向在读研究生的全国性数学建模竞赛。','https://cpipc.acge.org.cn/','published');
