"""Minimal purchase order review. Only the approval transaction creates a draft."""
import json
import sqlite3
from pathlib import Path


class Conflict(Exception):
    """The review or purchase order has already been processed."""


def connect(path=":memory:"):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS review (
            id INTEGER PRIMARY KEY, customer TEXT NOT NULL, po TEXT NOT NULL,
            revision INTEGER NOT NULL, state TEXT NOT NULL, source TEXT NOT NULL,
            candidate TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS draft (
            id INTEGER PRIMARY KEY, customer TEXT NOT NULL, po TEXT NOT NULL,
            review_id INTEGER UNIQUE REFERENCES review(id),
            sku TEXT NOT NULL, packs INTEGER NOT NULL, amount_fen INTEGER NOT NULL,
            UNIQUE(customer, po)
        );
        CREATE TABLE IF NOT EXISTS audit (
            review_id INTEGER REFERENCES review(id), revision INTEGER NOT NULL,
            actor TEXT NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(review_id,revision)
        );
    """)
    return db


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def submit(db, po="PO-37", customer="远川"):
    # One line, one mapped product, amounts in integer fen.
    source = dict(quantity=2, unit="箱", price_fen=10000, amount_fen=20000, sku="P80")
    candidate = dict(source, unit="包")
    with db:
        rid = db.execute("INSERT INTO review VALUES(NULL,?,?,1,'pending',?,?)",
                         (customer, po, encode(source), encode(candidate))).lastrowid
        log(db, rid, 1, "extractor", "pending", candidate)
    return rid


def log(db, rid, rev, actor, action, detail):
    db.execute("INSERT INTO audit(review_id,revision,actor,action,details) VALUES(?,?,?,?,?)",
               (rid, rev, actor, action, encode(detail)))


def get(db, rid):
    row = db.execute("SELECT * FROM review WHERE id=?", (rid,)).fetchone()
    if row is None:
        raise KeyError(rid)
    return dict(row, source=json.loads(row["source"]), candidate=json.loads(row["candidate"]))


def decide(db, rid, version, actor, action, *, unit=None, reason=""):
    if actor not in {"审核员甲", "审核员乙"}:
        raise PermissionError("仅模拟审核员可提交")
    if action not in {"approve", "return"}:
        raise ValueError("未知审核动作")
    if action == "return" and not reason.strip():
        raise ValueError("退回原因不能为空")
    try:
        with db:
            state = "approved" if action == "approve" else "returned"
            changed = db.execute("""UPDATE review SET state=?, revision=revision+1
                WHERE id=? AND revision=? AND state='pending'""", (state, rid, version))
            if not changed.rowcount:
                raise Conflict("此版本已处理，请刷新")
            row = get(db, rid)
            if action == "return":
                log(db, rid, version+1, actor, state, {"reason": reason})
                return None
            line = dict(row["candidate"], unit=unit)
            if line != row["source"]:
                raise ValueError("候选值与原文不符")
            if line["quantity"] * line["price_fen"] != line["amount_fen"]:
                raise ValueError("单价与数量乘积不符")
            packs = line["quantity"] * {"箱": 5, "包": 1}[unit]
            did = db.execute("INSERT INTO draft VALUES(NULL,?,?,?,?,?,?)",
                             (row["customer"],row["po"],rid,line["sku"],packs,
                              line["amount_fen"])).lastrowid
            log(db, rid, version+1, actor, state, {"line": line, "draft": did})
            return did
    except sqlite3.IntegrityError as exc:
        if "draft.customer, draft.po" in str(exc):
            raise Conflict("相同客户和单号已有草稿，请人工核对修订") from exc
        raise


if __name__ == "__main__":
    db = connect(Path(__file__).with_name("review.sqlite3"))
    row = db.execute("SELECT id FROM review WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
    rid = row[0] if row else submit(db, "PO-%03d" % (1+db.execute("SELECT count(*) FROM review").fetchone()[0]))
    record = get(db, rid)
    print(record["po"], "原单 2 箱，每箱 5 包，每箱 100 元。AI 候选 2 包，总额 200 元。")
    while True:
        answer = input("核对后输入单位（箱/包）并回车确认，输入 r 退回，q 保存待审并退出 > ").strip()
        if answer == "q":
            break
        try:
            if answer == "r":
                decide(db,rid,record["revision"],"审核员甲","return",reason=input("退回原因 > "))
                print("已退回，没有生成订单。")
            else:
                did = decide(db,rid,record["revision"],"审核员甲","approve",unit=answer)
                print("草稿",dict(db.execute("SELECT * FROM draft WHERE id=?",(did,)).fetchone()))
            break
        except ValueError as exc:
            print(exc)
        except Conflict as exc:
            print(exc)
            break
    db.close()
