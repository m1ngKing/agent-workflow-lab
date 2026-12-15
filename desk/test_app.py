"""API regression tests. All writes go to an isolated temporary database."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app
import engine

TEXT = """采购方：测试公司
订单编号：T-999
下单日期：2026-12-08
序号 商品名称 数量 单位 单价 金额
01 燕尾夹 25mm 2 盒 11.80 23.60
合计：23.60"""


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(app, "DB", Path(temp.name) / "test.db"))
        self.client = self.enterContext(
            TestClient(app.app, headers={"X-Desk": "local"})
        )
        self.bad, self.good, self.wrong = self.state()["orders"]

    def state(self):
        return self.client.get("/api/state").json()

    def import_doc(self, text=TEXT):
        return self.client.post("/api/import", data={"text": text})

    def submit(self, doc, action="approve", **overrides):
        body = {"version": doc["version"], "rows": doc["fields"], **overrides}
        return self.client.post("/api/orders/" + doc["id"] + "/" + action, json=body)

    def test_unit_interlock_and_conversion(self):
        self.assertEqual(422, self.submit(self.bad).status_code)
        self.bad["fields"][0]["unit"] = "箱"
        self.assertEqual(200, self.submit(self.bad, "save").status_code)
        self.assertEqual(409, self.submit(self.bad).status_code)
        self.assertEqual(200, self.submit(self.state()["orders"][0]).status_code)
        d = self.state()["drafts"][0]
        self.assertEqual(
            (10, "包", 64000),
            (d["rows"][0]["pieces"], d["rows"][0]["base"], d["total"]),
        )
        self.assertEqual("包", self.state()["orders"][0]["original"][0]["unit"])

    def test_two_writers(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.submit, [self.good, self.good]))
        self.assertEqual([200, 409], sorted(r.status_code for r in results))
        self.assertEqual(1, len(self.state()["drafts"]))

    def test_po_duplicate_and_return(self):
        self.assertEqual(200, self.import_doc().status_code)
        self.assertEqual(409, self.import_doc().status_code)
        d = self.state()["orders"][0]
        self.assertEqual(422, self.submit(d, "return").status_code)
        self.assertEqual(200, self.submit(d, "return", reason="补件").status_code)
        self.assertEqual(200, self.import_doc().status_code)
        self.assertEqual(409, self.submit(d).status_code)

    def test_amount_interlock(self):
        self.assertEqual(422, self.submit(self.wrong).status_code)
        self.import_doc(TEXT.replace("合计：23.60", "合计：99.99"))
        self.assertEqual(422, self.submit(self.state()["orders"][0]).status_code)
        self.assertFalse(self.state()["drafts"])

    def test_pdf_total_error_is_not_a_line_error(self):
        pdf = (app.ROOT / "samples" / "PO-2026-1215.pdf").read_bytes()
        response = self.client.post("/api/import", files={"file": ("order.pdf", pdf)})
        self.assertEqual(200, response.status_code)
        doc = self.state()["orders"][0]
        self.assertEqual(["total"], [issue["field"] for issue in doc["issues"]])
        source = doc["source"]
        self.assertEqual(1000, source["total"] - sum(row["amount"] for row in source["rows"]))
        self.assertEqual(422, self.submit(doc).status_code)
        self.assertEqual(200, self.submit(doc, "return", reason="原单多计 10 元").status_code)
        self.assertFalse(self.state()["drafts"])

    def test_bad_forms(self):
        for text in [
            TEXT.replace("01", "02"),
            TEXT.replace("11.80", "11.800"),
            TEXT.replace("23.60", "2,,3.60"),
            TEXT.replace("12-08", "13-08"),
        ]:
            self.assertEqual(422, self.import_doc(text).status_code)
        self.assertEqual(
            422,
            self.client.post(
                "/api/import", files={"file": ("order.pdf", b"plain")}
            ).status_code,
        )

    def test_tampering(self):
        self.assertEqual(
            422, self.submit(self.good, rows=self.good["fields"][:-1]).status_code
        )
        for key, value in [
            ("sku", "?"),
            ("qty", 2),
            ("price", 1),
            ("price", 1.33),
            ("unit", "卷"),
        ]:
            rows = [{**self.good["fields"][0], key: value}, *self.good["fields"][1:]]
            self.assertEqual(422, self.submit(self.good, rows=rows).status_code)
        self.assertFalse(self.state()["drafts"])

    def test_pdf_and_reset(self):
        pdf = self.client.get("/api/sample").content
        self.assertEqual(
            200,
            self.client.post("/api/import", files={"file": ("o.pdf", pdf)}).status_code,
        )
        doc = self.state()["orders"][0]
        self.assertEqual("C-025", doc["fields"][-1]["sku"])
        self.assertTrue(
            self.client.get("/api/preview/" + doc["id"]).content.startswith(b"\x89PNG")
        )
        self.submit(self.good)
        self.client.post("/api/demo/reset")
        self.assertEqual(4, len(self.state()["orders"]))
        self.assertEqual([], self.state()["drafts"])

    def test_model_reject(self):
        self.assertEqual("", engine.predict("笔记本电脑")[0])
        self.assertEqual("", engine.predict("雪糕")[0])
        self.assertEqual("N-005", engine.predict("A5 软面抄")[0])

    def test_llm_fallback(self):
        with patch.dict(
            os.environ, DANXU_LLM_URL="https://example.invalid", DANXU_LLM_MODEL="demo"
        ):
            for error in (httpx.ReadTimeout("timeout"), ValueError("invalid response")):
                with patch("engine.httpx.post", side_effect=error):
                    _, rows, mode, *_ = app.prepare(raw=TEXT, external=True)
                    self.assertEqual("C-025", rows[0]["sku"])
                    self.assertIn("异常", mode)
            with patch("engine.httpx.post") as post:
                post.return_value.json.return_value = {
                    "choices": [
                        {
                            "message": {
                                "content": '{"rows":[{"sku":"C-025","qty":2,"price":1180,"unit":"包"}]}'
                            }
                        }
                    ]
                }
                data, rows, mode, *_ = app.prepare(raw=TEXT, external=True)
                self.assertEqual("大模型辅助", mode)
                self.assertEqual("unit", engine.validate(data, rows)[0]["field"])
                self.assertNotIn(
                    "测试公司", post.call_args.kwargs["json"]["messages"][1]["content"]
                )

    def test_cross_origin(self):
        self.assertEqual(
            403,
            self.client.post(
                "/api/demo/reset", headers={"origin": "https://example.invalid"}
            ).status_code,
        )


if __name__ == "__main__":
    unittest.main()
