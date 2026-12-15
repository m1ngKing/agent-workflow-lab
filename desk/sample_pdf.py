"""Generate fictional one-page purchase orders. Binaries ship with the app."""

import os
from decimal import Decimal
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).parent
SAMPLES = [
    (
        "PO-2026-1208",
        "杭州青禾设计有限公司",
        "青禾设计",
        "QINGHE DESIGN",
        "2026-12-08",
        "余杭区文创路 18 号 A 座",
        [
            ("A4 复印纸 80g", 2, "箱", 125),
            ("黑色中性笔 0.5mm", 5, "盒", 24),
            ("A5 商务笔记本", 10, "本", 18),
            ("透明文件夹 A4", 20, "个", 4.5),
        ],
    ),
    (
        "PO-2026-1209",
        "湖畔创意工作室",
        "湖畔创意",
        "HUPAN STUDIO",
        "2026-12-09",
        "滨江区晓风路 6 号",
        [
            ("A5 软面抄", 15, "本", 16),
            ("签字笔 黑 0.5mm", 3, "盒", 24),
            ("便利贴 76mm", 6, "本", 5.5),
        ],
    ),
    (
        "PO-2026-1210",
        "杭州森屿文化有限公司",
        "森屿文化",
        "SENYU CULTURE",
        "2026-12-10",
        "西湖区松风路 39 号",
        [("A4 彩色长尾夹 25mm", 5, "盒", 15), ("A4 打印纸 80克", 8, "包", 25)],
    ),
    (
        "PO-2026-1211",
        "杭州星湾科技有限公司",
        "星湾科技",
        "XINGWAN TECH",
        "2026-12-11",
        "拱墅区望星路 27 号",
        [
            ("双面打印用纸 A4 80克", 3, "箱", 120),
            ("黑色水笔 0.5", 24, "支", 2),
            ("燕尾夹 25mm", 5, "盒", 14),
        ],
    ),
    (
        "PO-2026-1215",
        "杭州云栖创意有限公司",
        "云栖创意",
        "YUNQI STUDIO",
        "2026-12-15",
        "西湖区云杉路 16 号 B 座",
        [
            ("A4 复印纸 80g", 3, "箱", 120),
            ("黑色中性笔 0.5mm", 4, "盒", 24),
            ("A5 软面抄", 6, "本", 16),
            ("便利贴 76mm", 8, "本", 5.5),
        ],
    ),
]


def make(index, data):
    po, customer, brand, eng, date, address, lines = data
    width, height = 548, 564
    pdf = Canvas(
        str(ROOT / "samples" / (po + ".pdf")), pagesize=(width, height), invariant=True
    )
    pdf.setAuthor("单序 · 虚构样张")
    pdf.setTitle(po + " · 采购订单")
    ink = "#202f42"
    gray = "#506274"

    def t(x, y, msg, size=11, weight="r", color=ink, align="l"):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(weight, size)
        {"l": pdf.drawString, "r": pdf.drawRightString, "c": pdf.drawCentredString}[
            align
        ](x, height - y, str(msg))

    def line(y, x=32, end=516, col="#bfccd3", sw=0.7):
        pdf.setStrokeColor(HexColor(col))
        pdf.setLineWidth(sw)
        pdf.line(x, height - y, end, height - y)

    pdf.setFillColor(HexColor(ink))
    for j in range(3):
        pdf.saveState()
        pdf.translate(31 + j * 8, height - 53)
        pdf.skew(0, 18)
        pdf.rect(0, 0, 5, 13 + 5 * j, fill=1, stroke=0)
        pdf.restoreState()
    t(65, 42, brand, 13, "b")
    t(65, 54, eng, 7, "eb", gray)
    t(516, 50, "采购订单", 22, "b", ink, "r")
    line(69, col=ink, sw=1.3)
    t(32, 95, "采购方：" + customer, 11, "b")
    t(32, 118, "供应商：杭州文信办公用品有限公司")
    t(516, 95, "订单编号：" + po, 10.7, "r", gray, "r")
    t(516, 118, "下单日期：" + date, 10.7, "r", gray, "r")
    pdf.setFillColor(HexColor("#ecf0f3"))
    pdf.rect(32, height - 176, 484, 32, fill=1, stroke=0)
    xs = (47, 88, 284, 330, 407, 503)
    for i, name in enumerate(
        ["序号", "商品名称及规格", "数量", "单位", "单价（元）", "金额（元）"]
    ):
        t(xs[i], 165, name, 10.5, "b", ink, "l" if i < 2 else "r")
    total = Decimal(10 if po == "PO-2026-1215" else 0)
    for j, (name, q, unit, price) in enumerate(lines):
        sub = Decimal(str(price)) * q + (10 if index == 2 and j == 1 else 0)
        total += sub
        for i, val in enumerate(
            [str(j + 1).zfill(2), name, str(q), unit, f"{price:.2f}", f"{sub:.2f}"]
        ):
            t(
                xs[i],
                201 + 38 * j,
                val,
                11.6,
                "r",
                gray if i == 0 else ink,
                "l" if i < 2 else "r",
            )
        line(214 + 38 * j)
    y = 176 + 38 * len(lines)
    line(y, col="#8296a4", sw=1)
    t(45, y + 26, "含税合计（人民币）", 11, "b")
    t(503, y + 27, f"¥ {total:,.2f}", 15, "eb", ink, "r")
    line(y + 42)
    t(32, 404, "配送信息", 11, "b")
    t(32, 429, "送货地址：杭州市" + address, 10, "r", gray)
    t(32, 450, "备注：请按单据规格送货，外包装请标明采购单号。", 10, "r", gray)
    pdf.saveState()
    pdf.translate(445, height - 442)
    pdf.rotate(13)
    pdf.setStrokeColor(HexColor("#c45352"))
    pdf.setFillColor(HexColor("#c45352"))
    pdf.setStrokeAlpha(0.74)
    pdf.setFillAlpha(0.74)
    pdf.setLineWidth(1.9)
    pdf.circle(0, 0, 47)
    pdf.setLineWidth(0.7)
    pdf.circle(0, 0, 43)
    for j, char in enumerate(brand + "采购部"):
        pdf.saveState()
        pdf.rotate(64 - j * 21.3)
        pdf.setFont("b", 10)
        pdf.drawCentredString(0, 31, char)
        pdf.restoreState()
    pdf.setFont("b", 17)
    pdf.drawCentredString(0, -6, "样 张")
    pdf.setFont("b", 8.8)
    pdf.drawCentredString(0, -26, "仅 供 演 示")
    pdf.restoreState()
    line(511)
    t(32, 533, "采购部  /  办公物资", 9, "r", gray)
    t(516, 533, "第 1 页，共 1 页", 9, "r", gray, "r")
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    for name, font in [("r", "msyh.ttc"), ("b", "msyhbd.ttc"), ("eb", "arialbd.ttf")]:
        fm.registerFont(
            TTFont(
                name,
                os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", font),
            )
        )
    for i, data in enumerate(SAMPLES):
        make(i, data)
