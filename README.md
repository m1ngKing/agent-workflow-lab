# 单序 · 采购单智能复核

**一张 640 元的采购单，金额分毫不差，却可能少发 8 包纸。** 客户订了 2 箱，每箱 5 包。如果录成 2 包，数量和单价相乘依然正确。单序把原单与模型候选并排展示，逐行校验，审核员确认后才生成销售订单草稿。

[查看 46 秒演示视频](https://github.com/m1ngKing/agent-workflow-lab/raw/refs/heads/main/desk/media/walkthrough.mp4) · [静态截图](desk/preview.png) · [运行与设计说明](desk/README.md) · [接口测试](desk/test_app.py)

![单序操作演示，从核对 PDF、查看商品候选到修正单位和导出订单草稿](desk/media/review.gif)

## 哪些错误能被拦下？

| 情况 | 判断依据 | 处理结果 |
| --- | --- | --- |
| 2 箱被读成 2 包 | 候选单位与 PDF 原文不同 | 拦截审批。修正后，2 箱换算为 10 包 |
| 原单写着 8 × 25 = 210 | 用整数分重新计算每行金额 | 保留原始记录，退回客户核对 |
| 4 行都正确，合计却多了 10 元 | 逐行求和，与原单总额比对 | 展示差额，自动填入可编辑的退回原因 |
| 两个标签页先后审批同一张单 | 写事务中检查版本号及状态，数据库约束限制重复草稿 | 第二次提交返回 HTTP 409，只生成一份草稿 |

![合计差异示例，原单 606 元，明细 596 元，多计 10 元](desk/media/total-check.png)

## 在本地试一遍

需要 Python 3.12。仓库附带构建好的前端和模型参数，安装依赖后即可离线演示，无需 API 密钥。

```bash
git clone https://github.com/m1ngKing/agent-workflow-lab.git
cd agent-workflow-lab/desk
python -m venv .venv
```

Windows PowerShell 执行 `.\.venv\Scripts\Activate.ps1`，macOS 或 Linux 执行 `source .venv/bin/activate`。然后运行以下命令。

```bash
python -m pip install -r requirements.txt
python run.py
```

浏览器会打开 [本地工作台](http://127.0.0.1:8787)。第一张内置样例故意模拟单位误读，点击「改为『箱』」后确认生成草稿。也可以导入 [合计异常样例](desk/samples/PO-2026-1215.pdf)，检查系统能否识别 10 元差额。右上角「演示指南」可重置内置样例。

## 代码导览

| 入口 | 实现 |
| --- | --- |
| [复核界面](desk/frontend/main.tsx) | React 和 TypeScript 实现 PDF 原文定位、字段修订、金额对比、审批与 CSV 导出 |
| [解析与校验](desk/engine.py) | PDFium 读取文字及位置，保留原始行。模型只给出候选，服务端独立校验单位、数量和金额 |
| [本地分类器](desk/train.py) | 使用 49 条人工整理的商品名称训练字符 TF-IDF 与逻辑回归模型，在 6 类办公用品中推荐 SKU |
| [后端与存储](desk/app.py) | FastAPI 和 SQLite 在同一事务中完成版本校验、状态更新、草稿写入和操作记录 |
| [自动化测试](desk/test_app.py) | 在 desk 目录运行 `python -m unittest -v test_app`，覆盖并发审批、重复导入、补件、字段篡改与模型异常回退等场景 |

### 演示范围

本项目由 AI 辅助开发，使用虚构数据。默认在本机运行，只处理指定格式的单页文本 PDF 和粘贴文本，暂不支持扫描件 OCR。可选大模型接口使用模拟响应测试异常回退，尚未验证线上模型。审批仅生成草稿，不会写入外部 ERP。

### 其他实验

[命令行实验说明](EXPERIMENTS.md) 包含采购单审核的早期原型和销售额异动分析。后者用只读 SQL 工具逐层定位变化来源，保留查询证据和调用预算。仓库根目录运行 `python -m unittest -v test_lab` 可验证这两个实验。
