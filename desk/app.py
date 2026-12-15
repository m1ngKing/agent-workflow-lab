"""Local, single-user demo. Decisions are checked in SQLite, not in the browser."""

import json
import os
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import CATALOG, Batch, draft, parse, propose, read_pdf, validate

ROOT = Path(__file__).parent
DB = Path(os.getenv("DANXU_DB", ROOT / "data" / "orders.sqlite3"))
LLM = bool(os.getenv("DANXU_LLM_URL") and os.getenv("DANXU_LLM_MODEL"))


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def transaction(write=False):
    db = sqlite3.connect(DB, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def audit(db, uid, action, detail, who="系统"):
    db.execute(
        "INSERT INTO events(doc,action,detail,actor,ts) VALUES(?,?,?,?,?)",
        (uid, action, detail, who, now()),
    )


def prepare(binary=None, raw=None, scenario="", external=False):
    start = time.perf_counter()
    if binary:
        data, image = read_pdf(binary)
        kind = "PDF"
    else:
        data = parse([(s.strip(), None) for s in raw.splitlines() if s.strip()])
        image = None
        kind = "文本"
    values, mode = propose(data["rows"], external)
    if scenario == "单位误读":
        values[0]["unit"] = "包"
    elapsed = max(1, round(1000 * (time.perf_counter() - start)))
    return data, values, mode, scenario, kind, image, elapsed, raw


def insert(db, prepared):
    data, values, mode, scenario, kind, image, elapsed, raw = prepared
    prev = db.execute(
        "SELECT id,state FROM docs WHERE customer=? AND po=? ORDER BY seq DESC LIMIT 1",
        (data["customer"], data["po"]),
    ).fetchone()
    if prev and prev["state"] != "returned":
        raise HTTPException(
            409,
            dict(message="同一客户的采购单号已存在，已阻止重复导入。", id=prev["id"]),
        )
    uid = uuid.uuid4().hex
    db.execute(
        """INSERT INTO docs(id,po,customer,state,version,source,original,fields,mode,scenario,kind,image,elapsed,raw,created)
        VALUES(?,?,?,'pending',1,?,?,?,?,?,?,?,?,?,?)""",
        (
            uid,
            data["po"],
            data["customer"],
            pack(data),
            pack(values),
            pack(values),
            mode,
            scenario,
            kind,
            image,
            elapsed,
            raw,
            now(),
        ),
    )
    audit(
        db,
        uid,
        "补件重新导入" if prev else "原件解析",
        f"{kind} · {len(values)} 行明细 · 原文已保存",
    )
    audit(
        db,
        uid,
        "商品识别",
        f"{mode} · {elapsed} ms"
        + (" · 演示注入：第 1 行「箱」误读为「包」" if scenario == "单位误读" else ""),
    )
    issues = validate(data, values)
    audit(
        db,
        uid,
        "规则校验",
        "、".join(i["message"] for i in issues) or "字段与金额校验通过，等待人工确认",
    )
    return uid


def seed(db):
    for num, scene in [(1210, "金额不符"), (1209, "正常单据"), (1208, "单位误读")]:
        insert(
            db,
            prepare(
                (ROOT / "samples" / f"PO-2026-{num}.pdf").read_bytes(), scenario=scene
            ),
        )


def init():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with transaction(True) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS docs(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,
          po TEXT NOT NULL,customer TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,
          source TEXT,original TEXT,fields TEXT,mode TEXT,scenario TEXT,kind TEXT,image BLOB,elapsed INTEGER,raw TEXT,created TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS active_po ON docs(customer,po) WHERE state<>'returned';
        CREATE TABLE IF NOT EXISTS drafts(no INTEGER PRIMARY KEY AUTOINCREMENT,doc TEXT UNIQUE REFERENCES docs(id) ON DELETE CASCADE,
          po TEXT,customer TEXT,payload TEXT,created TEXT,UNIQUE(customer,po));
        CREATE TABLE IF NOT EXISTS events(n INTEGER PRIMARY KEY AUTOINCREMENT,doc TEXT REFERENCES docs(id) ON DELETE CASCADE,
          action TEXT,detail TEXT,actor TEXT,ts TEXT);
        """)
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM docs").fetchone():
            seed(db)


@asynccontextmanager
async def lifespan(app):
    init()
    yield


app = FastAPI(
    title="单序 · 智能采购单复核", lifespan=lifespan, docs_url=None, redoc_url=None
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (
            origin and origin != str(request.base_url).rstrip("/")
        ) or request.headers.get("X-Desk") != "local":
            return JSONResponse(
                {"detail": "仅允许本地工作台发起此操作"}, status_code=403
            )
        if int(request.headers.get("content-length", 0)) > 5_300_000:
            return JSONResponse({"detail": "单据不能超过 5 MB"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/state")
def state():
    with transaction() as db:
        orders = []
        for r in db.execute(
            "SELECT seq,id,po,customer,state,version,source,original,fields,mode,scenario,kind,elapsed,raw,created FROM docs ORDER BY seq DESC"
        ):
            d = dict(r)
            for key in ["source", "original", "fields"]:
                d[key] = json.loads(d[key])
            d["issues"] = validate(d["source"], d["fields"])
            orders.append(d)
        drafts = [
            dict(
                no="SO-" + str(r["no"]).zfill(5),
                id=r["doc"],
                date=r["created"],
                **json.loads(r["payload"]),
            )
            for r in db.execute("SELECT * FROM drafts ORDER BY no DESC")
        ]
        history = [dict(r) for r in db.execute("SELECT * FROM events ORDER BY n DESC")]
    return dict(
        orders=orders,
        drafts=drafts,
        history=history,
        llm=LLM,
        catalog={k: dict(name=v[0], units=v[1]) for k, v in CATALOG.items()},
    )


@app.get("/api/preview/{uid}")
def preview(uid: str):
    with transaction() as db:
        row = db.execute("SELECT image FROM docs WHERE id=?", (uid,)).fetchone()
    if not row or not row[0]:
        raise HTTPException(404, "缺少该单据预览")
    return Response(row[0], media_type="image/png")


@app.get("/api/sample")
def sample():
    return FileResponse(
        ROOT / "samples" / "PO-2026-1211.pdf", filename="PO-2026-1211.pdf"
    )


@app.post("/api/import")
def upload(
    file: UploadFile | None = File(None),
    text: str = Form(""),
    external: bool = Form(False),
):
    if external and not LLM:
        raise HTTPException(400, "尚未配置外部模型")
    if file:
        content = file.file.read(5_242_881)
        if len(content) > 5_242_880 or not content.startswith(b"%PDF-"):
            raise HTTPException(422, "请上传 5 MB 以内的 PDF")
    elif not text.strip() or len(text) > 8000:
        raise HTTPException(422, "请提供单据文本（不超过 8000 字）")
    else:
        content = None
    try:
        prepared = prepare(content, text if not file else None, external=external)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ArithmeticError:
        raise HTTPException(422, "请核对金额格式")
    with transaction(True) as db:
        return {"id": insert(db, prepared)}


@app.post("/api/demo/reset")
def reset():
    with transaction(True) as db:
        db.execute("DELETE FROM docs WHERE scenario<>''")
        try:
            seed(db)
        except HTTPException:
            raise HTTPException(409, "已导入的补件与演示单号冲突，未重置任何记录。")
    return {"ok": True}


class Update(Batch):
    version: int = Field(ge=1)
    reason: str = Field(default="", max_length=160)


@app.post("/api/orders/{uid}/{action}")
def decide(uid: str, action: str, body: Update):
    if action not in ("save", "return", "approve"):
        raise HTTPException(404)
    with transaction(True) as db:
        doc = db.execute("SELECT * FROM docs WHERE id=?", (uid,)).fetchone()
        if not doc:
            raise HTTPException(404, "单据不存在，可能已经重置")
        if doc["version"] != body.version or doc["state"] != "pending":
            raise HTTPException(
                409, "这张采购单已更新。请载入最新版本，当前操作未写入。"
            )
        data = json.loads(doc["source"])
        old = json.loads(doc["fields"])
        fields = [r.model_dump() for r in body.rows]
        if len(fields) != len(old):
            raise HTTPException(422, "不能增加或删除原始明细行")
        changes = []
        for n, (before, after) in enumerate(zip(old, fields), 1):
            for key, lbl in [
                ("unit", "单位"),
                ("qty", "数量"),
                ("sku", "商品"),
                ("price", "单价（分）"),
            ]:
                if before[key] != after[key]:
                    changes.append(
                        f"第 {n} 行{lbl}：{before[key] or '未指定'} → {after[key] or '未指定'}"
                    )
        issues = validate(data, fields)
        if action == "approve" and issues:
            raise HTTPException(422, issues[0]["message"])
        if action == "return" and not body.reason.strip():
            raise HTTPException(422, "请填写退回原因")
        new_state = {"save": "pending", "return": "returned", "approve": "approved"}[
            action
        ]
        db.execute(
            "UPDATE docs SET fields=?,version=version+1,state=? WHERE id=?",
            (pack(fields), new_state, uid),
        )
        if changes or action == "save":
            audit(db, uid, "保存修订", "；".join(changes) or "已保存当前明细", "审核员")
        if action == "return":
            audit(db, uid, "退回补件", body.reason.strip(), "审核员")
        if action == "approve":
            try:
                nr = db.execute(
                    "INSERT INTO drafts(doc,po,customer,payload,created) VALUES(?,?,?,?,?)",
                    (uid, doc["po"], doc["customer"], pack(draft(data, fields)), now()),
                ).lastrowid
            except sqlite3.IntegrityError:
                raise HTTPException(409, "订单已存在，未重复建单")
            audit(
                db, uid, "审核通过", "已生成销售草稿 SO-" + str(nr).zfill(5), "审核员"
            )
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="desk")
