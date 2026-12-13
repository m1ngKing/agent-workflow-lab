"""Offline tool-calling example with a deterministic planner and synthetic sales."""
import sqlite3
import sys


def dataset(case):
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE sales(period TEXT, country TEXT, sku TEXT, invoice TEXT,
                qty INTEGER, price_pence INTEGER)""")
    # Quantities at GBP 1 per unit. Every row is synthetic.
    examples = {
        "集中": [("英国","A",3000,2400),("英国","B",3000,2800),
                 ("法国","A",2000,1700),("德国","B",2000,2100)],
        "分散": [(country,"A",1600,1460) for country in ("英","法","德","比","荷")]
              + [(country,"B",400,340) for country in ("英","法","德","比","荷")],
        "持平": [("英国","A",500,500)],
    }
    for country,sku,old,new in examples[case]:
        db.executemany("INSERT INTO sales VALUES(?,?,?,?,?,?)",
                       [(p,country,sku,"100",v,100) for p,v in (("base",old),("now",new))])
    db.executemany("INSERT INTO sales VALUES('now','英国','A',?,?,?)",
                   [("C-sensitive",100,100),("101",-1,100),("102",2,0)])
    db.commit()
    db.execute("PRAGMA query_only=ON")
    return db


def breakdown(db, dimension, country=None):
    # Only expressions selected here can reach SQL. All filters use bound values.
    column = {"total":"'全部'", "country":"country", "product":"sku"}[dimension]
    sql = f"""SELECT {column} AS category,
              SUM(CASE WHEN period='now' THEN qty*price_pence ELSE -qty*price_pence END) AS delta
              FROM sales WHERE invoice NOT LIKE 'C%' AND qty>0 AND price_pence>0
              AND (? IS NULL OR country=?) GROUP BY 1 ORDER BY delta,category"""
    return dict(db.execute(sql,(country,country)))


def analyze(db, budget=3):
    evidence = []

    def call(dimension, country=None):
        if len(evidence) >= budget:
            raise RuntimeError("已达到调用预算")
        values = breakdown(db, dimension, country)
        evidence.append(dict(id="E"+str(len(evidence)+1),dimension=dimension,
                             country=country,delta_pence=values))
        return values

    total = call("total").get("全部",0)
    if total >= 0 or len(evidence) >= budget:
        return evidence
    groups = call("country")
    assert sum(groups.values()) == total
    if len(evidence) >= budget:
        return evidence
    worst = min(groups, key=groups.get)
    # Use gross declines for routing so growth elsewhere cannot inflate concentration.
    declines = sum(-v for v in groups.values() if v < 0)
    scope = worst if 2*abs(groups[worst]) >= declines else None
    items = call("product",scope)
    assert sum(items.values()) == (groups[scope] if scope else total)
    return evidence


if __name__=="__main__":
    case=sys.argv[1] if len(sys.argv)>1 else "集中"
    if case not in ("集中","分散","持平"):
        raise SystemExit("可选场景为 集中、分散、持平")
    db=dataset(case)
    result=analyze(db)
    for e in result:
        print(e["id"],e["dimension"],e["country"] or "全部国家",
              "  ".join(f"{k} £{v/100:+,.2f}" for k,v in e["delta_pence"].items()))
    print("没有库存记录，不能判断是否缺货。" if len(result)>1 else "未发现总销售额下滑。")
    db.close()
