宽带功放数字预失真数据分析
《AI：从零精通 DeepSeek》实践项目 选题二
刘子腾 24040411

项目概述
基于公开OpenDPD数据，分析数字预失真对功放输出波形、建模误差和邻道泄漏的影响。研究过程包括PA代理建模、神经网络DPD训练、传统MP-ILA对照、五个随机种子的数据复算，以及Zynq定点推理验证。DeepSeek参与分析方案与清洗代码设计，协作原文和校验过程单独保留。

本地目录
1. 实验部分：数据字典、原始I/Q数据、结果、图表、训练复现工程和硬件证据。
2. 实验结果与报告：项目分析报告、课件及离线结果演示。
3. AI使用记录：DeepSeek对话、迭代及校验记录。

阅读顺序
先阅读“实验结果与报告”中的项目说明与报告，再用浏览器打开该目录内的“OpenDPD_实验结果离线演示.html”，最后结合“实验部分”和“AI使用记录”检查数据、实验及修订依据。
本地历史实验的运行说明位于“实验部分/reproduction/README.md”。GitHub仓库采用英文目录，可从practical-project/README.md进入分析脚本、数据与结果。

主要结果与说明
DGRU相对同一PA代理中的无补偿基线，五种子平均NMSE降低28.50 dB，左右ACPR分别降低17.07和15.58 dB。与传统MP-ILA比较时，各指标不完全一致，需要同时考察NMSE和左右邻道泄漏。
补偿后波形由冻结PA代理预测；公开实测数据为无补偿采集。Zynq部分验证固定向量的板端数字推理，不作为真实射频闭环实测结果。

数据与方法来源
OpenDPD：https://github.com/lab-emi/OpenDPD
论文：https://arxiv.org/abs/2401.08318
课程仓库：https://github.com/Lzt-arch/deepseek-lesson-projects-and-coursework
项目入口：https://github.com/Lzt-arch/deepseek-lesson-projects-and-coursework/tree/main/practical-project
