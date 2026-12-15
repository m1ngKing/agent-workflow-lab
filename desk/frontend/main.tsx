import React, { useEffect, useState, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ScanText,
  Files,
  History,
  FileText,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Upload,
  Expand,
  Minus,
  Plus,
  X,
  Check,
  ClipboardCheck,
  Download,
  RotateCcw,
  CircleHelp,
  CircleCheck,
  AlertTriangle,
  Sparkles,
  ArrowRight,
  FileUp,
  FileCheck2,
  List,
  ScanLine,
  CornerUpLeft,
  PencilLine,
  Info,
  LoaderCircle,
  ShieldCheck,
  Layers,
  FolderOpen,
  Focus,
} from 'lucide-react'
import './style.css'

type Guess = { sku: string; unit: string; price: number; qty: number }
type Source = {
  name: string
  raw: string
  unit: string
  price: number
  qty: number
  amount: number
  box: [number, number] | null
  options: { code: string; score: number }[]
  suggested: string
}
type Order = {
  id: string
  po: string
  customer: string
  fields: Guess[]
  original: Guess[]
  state: string
  scenario: string
  version: number
  elapsed: number
  mode: string
  kind: string
  raw: string | null
  source: { date: string; total: number; rows: Source[] }
  issues: { index: number; field: string; message: string }[]
}
type Draft = {
  id: string
  no: string
  customer: string
  po: string
  date: string
  total: number
  rows: (Guess & { base: string; pieces: number; name: string; amount: number })[]
}
type Report = {
  orders: Order[]
  drafts: Draft[]
  catalog: Record<string, { name: string; units: Record<string, number> }>
  history: { n: number; doc: string; action: string; detail: string; ts: string; actor: string }[]
  llm: boolean
}
type Modal =
  | ''
  | 'guide'
  | 'reset'
  | 'queue'
  | 'import'
  | 'return'
  | 'approve'
  | 'edit'
  | 'preview'
  | 'history'
  | 'draft'
  | 'conflict'
  | 'model'
const textSample = [
  '采购方：杭州松林工作室',
  '订单编号：PO-' + new Date().toISOString().slice(0, 10).replaceAll('-', '') + '-01',
  '下单日期：' + new Date().toISOString().slice(0, 10),
  '序号 商品名称 数量 单位 单价 金额',
  '01 办公打印纸 A4 80克 2 箱 125.00 250.00',
  '02 黑色水笔 0.5mm 12 支 2.00 24.00',
  '合计：274.00',
].join('\n')
const cash = (v: number) =>
  (v / 100).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const time = (x: string) => x.slice(0, 19).replace('T', ' ')
const num = (i: number) => String(i + 1).padStart(2, '0')
const status: Record<string, string> = { pending: '待复核', approved: '已通过', returned: '已退回' }
const titles: Record<Modal, string> = {
  '': '',
  guide: '演示指南',
  reset: '重置演示单据',
  queue: '单据列表',
  import: '导入采购单',
  return: '退回补件',
  approve: '确认审核',
  edit: '复核商品明细',
  preview: '采购单原件',
  history: '本单记录',
  draft: '销售订单草稿',
  conflict: '单据状态已变化',
  model: '识别与校验依据',
}
function Badge({ state }: { state: string }) {
  return (
    <span className={'pill ' + state}>
      <i />
      {status[state]}
    </span>
  )
}
function saveFile(d: Draft) {
  const rows = [
    [
      '销售单号',
      '客户',
      '采购单号',
      'SKU',
      '标准商品',
      '采购数量',
      '单位',
      '库存数量',
      '库存单位',
      '单价（元）',
      '金额（元）',
    ],
    ...d.rows.map((r) => [
      d.no,
      d.customer,
      d.po,
      r.sku,
      r.name,
      r.qty,
      r.unit,
      r.pieces,
      r.base,
      (r.price / 100).toFixed(2),
      (r.amount / 100).toFixed(2),
    ]),
  ]
  const csv = rows
    .map((l) =>
      l
        .map(
          (val) =>
            '"' +
            String(val)
              .replace(/^\s*[=+\-@]/, (m) => "'" + m)
              .replaceAll('"', '""') +
            '"',
        )
        .join(','),
    )
    .join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' }))
  link.download = d.no + '.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 3000)
}
function App() {
  const [data, setData] = useState<Report | null>(null),
    [id, setId] = useState(''),
    [tab, setTab] = useState(0),
    [modal, setModal] = useState<Modal>(''),
    [zoom, setZoom] = useState(100)
  const [sel, setSel] = useState(0),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [toast, setToast] = useState(''),
    [reason, setReason] = useState('')
  const [edit, setEdit] = useState<Guess>({ sku: '', unit: '', qty: 0, price: 0 }),
    [price, setPrice] = useState(''),
    [mode, setMode] = useState(0),
    [text, setText] = useState(''),
    [file, setFile] = useState<File>(),
    [useLLM, setLLM] = useState(false),
    [jump, setJump] = useState('')
  const timer = useRef<number>(0),
    dialog = useRef<HTMLDialogElement>(null),
    fileInput = useRef<HTMLInputElement>(null),
    paper = useRef<HTMLDivElement>(null)
  const notify = (msg: string) => {
    setToast(msg)
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setToast(''), 3200)
  }
  const open = (m: Modal) => {
    setError('')
    setJump('')
    setModal(m)
  }
  const close = () => {
    if (!busy) open('')
  }
  useEffect(() => {
    if (modal) dialog.current?.showModal()
    else dialog.current?.close()
    if (dialog.current) dialog.current.scrollTop = 0
  }, [modal])
  const selectOrder = (o: Order) => {
    setId(o.id)
    setSel(Math.max(0, o.issues[0]?.index ?? 0))
    setZoom(100)
    setTab(0)
    open('')
  }
  async function refresh(focus?: string) {
    const r = await fetch('/api/state')
    if (!r.ok) throw new Error('读取失败，请重试。')
    const value: Report = await r.json()
    setData(value)
    if (focus !== undefined || !value.orders.find((x) => x.id === id)) {
      const primary =
        value.orders.find((x) => x.id === focus) ||
        value.orders.find((x) => x.state === 'pending') ||
        value.orders[0]
      selectOrder(primary)
    }
    return value
  }
  useEffect(() => {
    refresh('').catch(() => setError('未能连接本地服务，请检查启动窗口。'))
  }, [])
  const list = data?.orders ?? [],
    pos = Math.max(
      0,
      list.findIndex((x) => x.id === id),
    ),
    order = list[pos]
  useEffect(() => {
    if (!paper.current) return
    const active = paper.current.querySelector('.hit.active, .rawrow')
    if (active && (zoom > 100 || active.classList.contains('rawrow'))) {
      const view = paper.current,
        row = active.getBoundingClientRect(),
        box = view.getBoundingClientRect()
      if (row.top < box.top || row.bottom > box.bottom) view.scrollTop += row.top - box.top - box.height / 2
    }
    const table = document.querySelector('.tablebox'),
      chosen = document.querySelector('.item.focus')
    if (table && chosen && table.scrollHeight > table.clientHeight) {
      const y = chosen.getBoundingClientRect().top - table.getBoundingClientRect().top
      if (y < 35 || y + chosen.clientHeight > table.clientHeight)
        table.scrollTop += y - table.clientHeight / 2
    }
  }, [sel, zoom, id])
  if (!data || !order)
    return (
      <div className="loading">
        {error ? (
          <>
            <p>{error}</p>
            <button onClick={() => location.reload()}>重新加载</button>
          </>
        ) : (
          <>
            <LoaderCircle className="spin" /> 正在加载复核工作台…
          </>
        )}
      </div>
    )
  const { catalog, drafts, history } = data,
    { fields, source, issues, state } = order
  const pending = state === 'pending',
    selected = source.rows[sel] || source.rows[0]
  const current = drafts.find((d) => d.id === order.id)
  const conflict = issues[0]
  const totalIssue = issues.some((issue) => issue.field === 'total')
  // Compare the original line amounts in fen, exactly as the server does.
  // A bad quantity × price is a separate, line-level discrepancy.
  const lineSum = source.rows.reduce((sum, row) => sum + row.amount, 0)
  const difference = source.total - lineSum
  const direction = difference > 0 ? '多计' : '少计'
  const signedDifference = (difference > 0 ? '+' : '−') + '¥' + cash(Math.abs(difference))
  const totalReason = totalIssue
    ? `原单合计 ¥${cash(source.total)}，明细合计 ¥${cash(lineSum)}，原单${direction} ¥${cash(Math.abs(difference))}。请核对后重新提供采购单。`
    : ''
  const remaining = list.filter((o) => o.state === 'pending')
  const incompatible = conflict?.field === 'amount'
  const corrected = JSON.stringify(fields) !== JSON.stringify(order.original)
  const events = history.filter((item) => item.doc === order.id)
  const showImport = (preset = '') => {
    setMode(preset ? 1 : 0)
    setText(preset)
    setFile(undefined)
    setLLM(false)
    open('import')
  }
  const showEdit = (i: number) => {
    setSel(i)
    setEdit({ ...fields[i] })
    setPrice((fields[i].price / 100).toFixed(2))
    open('edit')
  }
  async function post(url: string, body: FormData | object) {
    const form = body instanceof FormData
    const r = await fetch(url, {
      method: 'POST',
      headers: form ? { 'X-Desk': 'local' } : { 'X-Desk': 'local', 'Content-Type': 'application/json' },
      body: form ? body : JSON.stringify(body),
    })
    const json = await r.json()
    if (!r.ok) {
      if (r.status === 409 && typeof json.detail === 'string') {
        open('conflict')
        throw new Error(json.detail)
      }
      if (json.detail?.id) setJump(json.detail.id)
      throw new Error(
        json.detail?.message || (typeof json.detail === 'string' ? json.detail : '请检查字段和文件格式。'),
      )
    }
    return json
  }
  async function run(fn: () => Promise<void>) {
    if (busy) return
    setBusy(true)
    setError('')
    setJump('')
    try {
      await fn()
    } catch (e) {
      setError(e instanceof TypeError ? '服务连接中断，请重试。' : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function update(action: string, rows = fields) {
    run(async () => {
      await post('/api/orders/' + order.id + '/' + action, {
        version: order.version,
        rows,
        reason: action === 'return' ? reason : '',
      })
      const next = await refresh(order.id)
      const o = next.orders.find((x) => x.id === order.id)
      if (action === 'approve' && o) {
        open('draft')
        notify('审核通过，已生成销售草稿')
      } else if (action === 'return') notify('已退回，未生成草稿')
      else notify(o?.issues.length ? '修订已保存，请继续核对' : '校验通过，可以确认审核')
    })
  }
  function fix() {
    if (!conflict) return
    const j = conflict.index
    if (conflict.field === 'sku' || conflict.field === 'pack') {
      showEdit(j)
      return
    }
    if (incompatible) {
      setReason('原单金额与明细计算结果不符，请核对后重新提供采购单。')
      open('return')
      return
    }
    const k = conflict.field as 'unit' | 'qty' | 'price'
    update(
      'save',
      fields.map((x, i) => (i !== j ? x : { ...x, [k]: source.rows[j][k] })),
    )
  }
  function importDoc() {
    if (!mode && !file) {
      setError('请先选择一份 PDF。')
      return
    }
    const body = new FormData()
    if (mode) body.append('text', text)
    else body.append('file', file!)
    if (useLLM) body.append('external', 'true')
    run(async () => {
      const v = await post('/api/import', body)
      await refresh(v.id)
      notify('导入成功，等待人工复核')
    })
  }
  const goto = (i: number) => {
    open('')
    setTab(i)
  }
  const msg = () => {
    if (!conflict) return ''
    const r = source.rows[conflict.index],
      f = fields[conflict.index]
    if (conflict.field === 'unit') return '原单为「' + r.unit + '」，识别为「' + f.unit + '」'
    if (conflict.field === 'amount')
      return '原单行金额 ¥' + cash(r.amount) + '，按数量计算应为 ¥' + cash(r.qty * r.price)
    if (conflict.field === 'sku') return '模型未能可靠匹配，需手动指定商品'
    if (conflict.field === 'pack') return '请核对 SKU 与原单规格'
    return '请按采购单原文修正'
  }
  const viewSource = (large = false) => (
    <div className={'viewport ' + (large ? 'big' : '')} ref={large ? undefined : paper}>
      {order.raw ? (
        <pre className="textSource" style={{ fontSize: (14 * zoom) / 100 }}>
          {order.raw.split('\n').map((line, i) => (
            <span key={i} className={selected.raw === line.trim() ? 'rawrow' : ''}>
              {line + '\n'}
            </span>
          ))}
        </pre>
      ) : (
        <div className="paper" style={{ width: zoom + '%', '--zoom': zoom / 100 } as React.CSSProperties}>
          <img src={'/api/preview/' + order.id} alt={order.po + ' 的采购单原件'} />
          {source.rows.map(
            (r, i) =>
              r.box && (
                <button
                  key={i}
                  aria-label={'定位第 ' + (i + 1) + ' 行'}
                  className={
                    'hit ' + (i === sel ? 'active ' : '') + (issues.some((w) => w.index === i) ? 'warn' : '')
                  }
                  style={{ top: r.box[0] - 1.65 + '%', height: r.box[1] + 3.3 + '%' }}
                  onClick={() => setSel(i)}
                />
              ),
          )}
        </div>
      )}
    </div>
  )
  const zoomTools = (
    <div className="inline zoom">
      <button className="icon" aria-label="缩小" disabled={zoom <= 75} onClick={() => setZoom(zoom - 25)}>
        <Minus />
      </button>
      <button className="bare pct" onClick={() => setZoom(100)} title="恢复原始比例">
        {zoom}%
      </button>
      <button className="icon" aria-label="放大" disabled={zoom >= 200} onClick={() => setZoom(zoom + 25)}>
        <Plus />
      </button>
      {modal !== 'preview' && (
        <>
          <em />
          <button aria-label="放大预览" className="icon" onClick={() => open('preview')}>
            <Expand />
          </button>
        </>
      )}
    </div>
  )
  const ledger = (all: boolean) => (
    <div className="events">
      {(all ? history : events).map((e) => (
        <div key={e.n}>
          <span className={'evsymbol ' + (e.actor === '系统' ? '' : 'human')}>
            {e.actor === '系统' ? <Layers /> : <ClipboardCheck />}
          </span>
          <div>
            <b>{e.action}</b>
            <small>
              {e.actor} · {time(e.ts)}
            </small>
            <p>{e.detail}</p>
          </div>
          {all && (
            <button className="link" onClick={() => selectOrder(list.find((o) => o.id === e.doc)!)}>
              {list.find((o) => o.id === e.doc)?.po}
              <ChevronRight />
            </button>
          )}
        </div>
      ))}
    </div>
  )
  const showAmount = (
    <span className="total">
      <span>合计金额</span>
      <strong>¥{cash(source.total)}</strong>
    </span>
  )
  const nextPending = remaining.find((o) => o.id !== order.id)
  return (
    <>
      <header className="top">
        <div className="container nav">
          <button className="brand bare" onClick={() => goto(0)} aria-label="单序首页">
            <svg viewBox="0 0 40 40" style={{ width: 36, height: 36 }} fill="none" aria-hidden="true">
              <rect width="40" height="40" rx="11" fill="#007c69" />
              <path d="M9 11h23l-6 6H9z" fill="white" />
              <path d="M9 20h15l-6 6H9z" fill="#99ebcd" />
              <path
                d="M20 27l4 4 8-10"
                stroke="white"
                strokeWidth="3.3"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            单序
          </button>
          <nav>
            {['智能复核', '订单草稿', '操作记录'].map((v, i) => (
              <button key={i} className={tab === i ? 'selected' : ''} onClick={() => goto(i)}>
                {[<ScanText />, <Files />, <History />][i]}
                {v}
                {i === 1 && drafts.length > 0 && <span className="count">{drafts.length}</span>}
              </button>
            ))}
          </nav>
          <div className="right inline">
            <button className="bare guide" onClick={() => open('guide')}>
              <CircleHelp />
              演示指南
            </button>
            <em />
            <div className="avatar">秦</div>
          </div>
        </div>
      </header>
      <main className="container">
        <div className="pageTitle">
          <div className="inline title">
            <h1>{['采购单复核', '订单草稿', '操作记录'][tab]}</h1>
            {!tab ? (
              <Badge state={state} />
            ) : (
              <span className="muted">{tab === 1 ? drafts.length + ' 份' : history.length + ' 条'}</span>
            )}
          </div>
          <div className="inline actions">
            {!tab && (
              <div className="inline pager">
                <button
                  className="icon"
                  aria-label="上一张"
                  disabled={!pos}
                  onClick={() => selectOrder(list[pos - 1])}
                >
                  <ChevronLeft />
                </button>
                <span>
                  {pos + 1} <i>/</i> {list.length}
                </span>
                <button
                  className="icon"
                  aria-label="下一张"
                  disabled={pos === list.length - 1}
                  onClick={() => selectOrder(list[pos + 1])}
                >
                  <ChevronRight />
                </button>
              </div>
            )}
            <button onClick={() => open('queue')}>
              <List />
              单据列表
            </button>
            <button className="primary" onClick={() => showImport()}>
              <Upload />
              导入采购单
            </button>
          </div>
        </div>
        {error && !modal && (
          <div role="alert" className="error">
            {error}
            <button className="link" onClick={() => refresh(order.id)}>
              刷新
            </button>
          </div>
        )}
        {tab === 0 ? (
          <div className="split">
            <section className="panel left">
              <div className="bar">
                <div className="inline">
                  <FileText className="pdficon" />
                  <b>
                    {order.po}.{order.raw ? 'txt' : 'pdf'}
                  </b>
                </div>
                {zoomTools}
              </div>
              {viewSource()}
              <div className="sourceFoot">
                <span>
                  <Focus />
                  已定位第 {sel + 1} 行原文
                </span>
                <span>{order.raw ? '原始文本' : '第 1 页 / 共 1 页'}</span>
              </div>
            </section>
            <section className="panel review">
              <div className="bar">
                <div className="inline">
                  <span className="magic">
                    <Sparkles />
                  </span>
                  <b>AI 提取结果</b>
                </div>
                <button className="bare modelLink" onClick={() => open('model')}>
                  <i />
                  {order.mode}
                  <Info />
                </button>
              </div>
              <div className="metadata">
                <div>
                  <small>采购方</small>
                  <strong>{order.customer}</strong>
                </div>
                <div>
                  <small>采购单号</small>
                  <strong>{order.po}</strong>
                </div>
                <div>
                  <small>下单日期</small>
                  <strong>{source.date}</strong>
                </div>
              </div>
              <div className="detail">
                <div className="subhead">
                  <b>
                    商品明细 <span>{fields.length}</span>
                  </b>
                  <button className="bare historyBtn" onClick={() => open('history')}>
                    <History />
                    本单记录
                  </button>
                </div>
                <div className="tablebox">
                  <div className="tr th">
                    <span>商品 / SKU</span>
                    <span>数量</span>
                    <span>单位</span>
                    <span>单价</span>
                    <span>金额</span>
                    <span>校验</span>
                  </div>
                  {fields.map((f, i) => {
                    const bad = issues.filter((w) => w.index === i)
                    const r = source.rows[i]
                    return (
                      <div
                        className={'tr item ' + (i === sel ? 'focus ' : '') + (bad.length ? 'bad' : '')}
                        key={i}
                      >
                        <button className="product" onClick={() => setSel(i)} title={'查看原文 · ' + r.name}>
                          <span>{r.name}</span>
                          <small>{f.sku || '未匹配'}</small>
                        </button>
                        <span>{f.qty}</span>
                        <button
                          className={'unit ' + (bad.find((w) => w.field === 'unit') ? 'badunit' : '')}
                          onClick={() => showEdit(i)}
                          aria-label={'第 ' + (i + 1) + ' 行单位 ' + f.unit}
                        >
                          {f.unit}
                          {pending && <ChevronDown />}
                        </button>
                        <span>{cash(f.price)}</span>
                        <span>{cash(f.price * f.qty)}</span>
                        <button
                          aria-label={'复核第 ' + (i + 1) + ' 行'}
                          className="indicator"
                          onClick={() => showEdit(i)}
                        >
                          {bad.length ? <AlertTriangle /> : <CircleCheck />}
                          <PencilLine className="pen" />
                        </button>
                      </div>
                    )
                  })}
                </div>
                <div className="footline">
                  <button className="bare modelLink" onClick={() => showEdit(sel)}>
                    <ScanLine />
                    核对第 {sel + 1} 行<ChevronRight />
                  </button>
                  {totalIssue ? <span className="muted">共 {source.rows.length} 行明细</span> : showAmount}
                </div>
              </div>
              <div className="resultPad">
                {totalIssue && (
                  <section className="totalIssue" role="status" aria-label="原单合计金额异常">
                    <div className="totalIssueHeading">
                      <AlertTriangle />
                      <b>原单合计金额异常</b>
                      <span>原单{direction}</span>
                    </div>
                    <dl>
                      <div>
                        <dt>原单合计</dt>
                        <dd>¥{cash(source.total)}</dd>
                      </div>
                      <div>
                        <dt>明细合计</dt>
                        <dd>¥{cash(lineSum)}</dd>
                      </div>
                      <div>
                        <dt>差异金额</dt>
                        <dd>{signedDifference}</dd>
                      </div>
                    </dl>
                    {pending && (
                      <button
                        disabled={busy}
                        onClick={() => {
                          setReason(totalReason)
                          open('return')
                        }}
                      >
                        填写原因
                      </button>
                    )}
                  </section>
                )}
                {pending && conflict ? (
                  conflict.field === 'total' ? null : (
                    <div className="notice issue" role="status">
                      <AlertTriangle />
                      <div>
                        <b>
                          {conflict.index >= 0 ? '第 ' + (conflict.index + 1) + ' 行 · ' : ''}
                          {conflict.message}
                        </b>
                        <p>
                          {msg()}
                          {order.scenario === '单位误读' &&
                          conflict.index === 0 &&
                          conflict.field === 'unit' &&
                          fields[0].unit === '包'
                            ? '（模拟误读）'
                            : ''}
                        </p>
                      </div>
                      <button disabled={busy} onClick={fix}>
                        {incompatible
                          ? '填写原因'
                          : conflict.field === 'unit'
                            ? '改为「' + source.rows[conflict.index].unit + '」'
                            : ['sku', 'pack'].includes(conflict.field)
                              ? '核对商品'
                              : '采用原值'}
                      </button>
                    </div>
                  )
                ) : (
                  <div className={'notice ' + (state === 'returned' ? 'neutral' : 'ok')}>
                    {state === 'returned' ? <CornerUpLeft /> : <ShieldCheck />}
                    <div>
                      <b>
                        {state === 'returned'
                          ? '已退回补件'
                          : current
                            ? '已生成草稿 ' + current.no
                            : corrected
                              ? '修订已保存，全部校验通过'
                              : '全部明细校验通过'}
                      </b>
                      <p>
                        {state === 'returned'
                          ? events[0]?.detail
                          : current
                            ? '原始记录已保留，本单不可重复审批。'
                            : corrected && fields[0].sku === 'P-080' && fields[0].unit === '箱'
                              ? '第 1 行按每箱 ' +
                                catalog['P-080'].units['箱'] +
                                ' 包换算，共 ' +
                                fields[0].qty * catalog['P-080'].units['箱'] +
                                ' 包。'
                              : '请核对原文和商品匹配结果后确认。'}
                      </p>
                    </div>
                  </div>
                )}
              </div>
              <div className="reviewFooter">
                <span className="version">版本 v{order.version}</span>
                {pending ? (
                  <>
                    <button
                      onClick={() => {
                        setReason(totalReason)
                        open('return')
                      }}
                    >
                      <CornerUpLeft />
                      退回补件
                    </button>
                    <button disabled={!!conflict || busy} className="primary" onClick={() => open('approve')}>
                      <ClipboardCheck />
                      确认并生成草稿
                    </button>
                  </>
                ) : (
                  <>
                    {nextPending && (
                      <button onClick={() => selectOrder(nextPending)}>
                        下一张待审
                        <ArrowRight />
                      </button>
                    )}
                    {current ? (
                      <button className="primary" onClick={() => open('draft')}>
                        查看草稿
                      </button>
                    ) : (
                      <button className="primary" onClick={() => showImport(order.raw || '')}>
                        导入补件
                      </button>
                    )}
                  </>
                )}
              </div>
            </section>
          </div>
        ) : tab === 1 ? (
          <section className="panel listing">
            {drafts.length ? (
              drafts.map((d) => (
                <div className="record" key={d.id}>
                  <FileCheck2 />
                  <div className="grow">
                    <b>{d.customer}</b>
                    <small>
                      {d.no} · {d.po} · {time(d.date)}
                    </small>
                  </div>
                  <b>¥{cash(d.total)}</b>
                  <button
                    onClick={() => {
                      setId(d.id)
                      setSel(0)
                      open('draft')
                    }}
                  >
                    查看明细
                  </button>
                  <button className="icon" aria-label="下载 CSV" onClick={() => saveFile(d)}>
                    <Download />
                  </button>
                </div>
              ))
            ) : (
              <div className="empty">
                <FolderOpen />
                <h2>还没有订单草稿</h2>
                <p>审核通过的采购单会保存在这里。</p>
                <button onClick={() => goto(0)}>返回复核</button>
              </div>
            )}
          </section>
        ) : (
          <section className="panel listing">{ledger(true)}</section>
        )}
      </main>

      <dialog
        ref={dialog}
        className={'dialog ' + modal}
        aria-labelledby="dlgTitle"
        onCancel={(e) => {
          e.preventDefault()
          close()
        }}
        onClick={(e) => {
          if (e.target === dialog.current) close()
        }}
      >
        <div className="dialogWrap">
          <div className="bar">
            <h2 id="dlgTitle">{titles[modal]}</h2>
            {modal === 'preview' && zoomTools}
            <button className="icon" aria-label="关闭" disabled={busy} onClick={close}>
              <X />
            </button>
          </div>
          <div className="content">
            {modal === 'guide' && (
              <>
                <p>单序把采购单转成销售草稿。模型负责推荐，审核员决定是否建单。</p>
                {['单位误读', '正常单据', '金额不符'].map((scenario, j) => (
                  <button
                    className="step"
                    key={scenario}
                    onClick={() => selectOrder(list.find((o) => o.scenario === scenario)!)}
                  >
                    <span>{num(j)}</span>
                    <div>
                      <b>{scenario}</b>
                      <small>
                        {
                          [
                            '金额正确但单位错误。定位原文，把“包”改回“箱”，再确认。',
                            '查看商品匹配依据，确认后导出 CSV。',
                            '客户原单的乘积有误，需要填写原因并退回。',
                          ][j]
                        }
                      </small>
                    </div>
                    <ChevronRight />
                  </button>
                ))}
                <p className="hint">
                  用两个浏览器标签打开同一张待审单，先后提交，第二个标签会收到版本冲突提示。演示数据均为虚构。
                </p>
                <div className="bottom">
                  <button onClick={() => open('reset')}>
                    <RotateCcw />
                    重置演示
                  </button>
                  <button
                    className="primary"
                    onClick={() => selectOrder(list.find((o) => o.scenario === '单位误读')!)}
                  >
                    开始演示
                    <ArrowRight />
                  </button>
                </div>
              </>
            )}
            {modal === 'reset' && (
              <>
                <p>清除三张内置样例的草稿和操作记录，并恢复初始状态。你导入的单据不受影响。</p>
                <div className="bottom">
                  <button onClick={close}>取消</button>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        await post('/api/demo/reset', {})
                        await refresh('')
                        notify('演示单据已重置')
                      })
                    }
                  >
                    确认重置
                  </button>
                </div>
              </>
            )}
            {modal === 'queue' && (
              <>
                <div className="subhead">
                  <span>
                    共 {list.length} 张 · {remaining.length} 张待复核
                  </span>
                  <button className="link" onClick={() => showImport()}>
                    导入采购单
                  </button>
                </div>
                {list.map((o) => (
                  <button
                    className={'step ' + (o.id === id ? 'here' : '')}
                    key={o.id}
                    onClick={() => selectOrder(o)}
                  >
                    <FileText />
                    <div>
                      <b>{o.customer}</b>
                      <small>
                        {o.po}　{o.scenario || o.kind} · ¥{cash(o.source.total)}
                      </small>
                    </div>
                    <Badge state={o.state} />
                  </button>
                ))}
              </>
            )}
            {modal === 'import' && (
              <>
                <div className="modes">
                  {['上传 PDF', '粘贴文本'].map((s, i) => (
                    <button
                      key={s}
                      disabled={busy}
                      onClick={() => {
                        setMode(i)
                        setError('')
                        setJump('')
                      }}
                      className={mode === i ? 'on' : ''}
                    >
                      {s}
                    </button>
                  ))}
                </div>
                {!mode ? (
                  <>
                    <input
                      type="file"
                      hidden
                      accept=".pdf,application/pdf"
                      ref={fileInput}
                      onChange={(e) => setFile(e.target.files?.[0])}
                    />
                    <button
                      className="drop"
                      disabled={busy}
                      onDrop={(e) => {
                        e.preventDefault()
                        setFile(e.dataTransfer.files?.[0])
                        setError('')
                      }}
                      onDragOver={(e) => e.preventDefault()}
                      onClick={() => fileInput.current?.click()}
                    >
                      <FileUp />
                      <b>{file?.name || '点击选择或拖入采购单 PDF'}</b>
                      <small>单页文本 PDF · 最大 5 MB</small>
                    </button>
                    <p className="hint">
                      支持与样例相同的中文表格，暂不支持扫描件、跨页或合并单元格。单据保存在本机。
                    </p>
                    <a href="/api/sample" download>
                      <Download />
                      下载可导入的 PDF 样例
                    </a>
                  </>
                ) : (
                  <>
                    <div className="subhead">
                      <small>每行一条明细，用空格分隔</small>
                      <button className="link" onClick={() => setText(textSample)}>
                        填入示例
                      </button>
                    </div>
                    <textarea
                      aria-label="采购单文本"
                      rows={9}
                      placeholder={textSample}
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                      disabled={busy}
                    />
                    <small>可把“办公打印纸 A4 80克”换成“复印纸”再试。重复导入时请更换订单编号。</small>
                  </>
                )}
                {data.llm && (
                  <label className="external">
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={useLLM}
                      onChange={(e) => setLLM(e.target.checked)}
                    />{' '}
                    允许把商品明细文本发送至已配置的外部模型
                  </label>
                )}
                <div className="bottom">
                  <button onClick={close} disabled={busy}>
                    取消
                  </button>
                  <button className="primary" disabled={busy} onClick={importDoc}>
                    {busy ? (
                      <>
                        <LoaderCircle className="spin" />
                        识别中
                      </>
                    ) : (
                      <>
                        <Sparkles />
                        识别并复核
                      </>
                    )}
                  </button>
                </div>
              </>
            )}
            {modal === 'preview' && viewSource(true)}
            {modal === 'history' && ledger(false)}
            {modal === 'edit' && (
              <>
                <div className="quote">
                  <small>原文 · 第 {sel + 1} 行</small>
                  <b>{selected.raw}</b>
                </div>
                <label>
                  标准商品
                  <select
                    disabled={!pending}
                    value={edit.sku}
                    onChange={(e) => setEdit({ ...edit, sku: e.target.value })}
                  >
                    <option value="">暂不匹配</option>
                    {Object.entries(catalog).map(([key, val]) => (
                      <option key={key} value={key}>
                        {key}　{val.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="rowInputs">
                  <label>
                    数量
                    <input
                      type="number"
                      min="1"
                      max="99999"
                      value={edit.qty || ''}
                      disabled={!pending}
                      onChange={(e) => setEdit({ ...edit, qty: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    单位
                    <select
                      disabled={!pending}
                      value={edit.unit}
                      onChange={(e) => setEdit({ ...edit, unit: e.target.value })}
                    >
                      {[
                        ...new Set([
                          selected.unit,
                          edit.unit,
                          ...Object.keys(catalog[edit.sku]?.units || {}),
                        ]),
                      ].map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    单价（元）
                    <input
                      inputMode="decimal"
                      value={price}
                      disabled={!pending}
                      onChange={(e) => setPrice(e.target.value)}
                    />
                  </label>
                </div>
                <p className="hint">
                  初次提取　{order.original[sel].qty} {order.original[sel].unit} × ¥
                  {cash(order.original[sel].price)}　·　{order.original[sel].sku || '未匹配'}
                </p>
                {catalog[edit.sku] && (
                  <p>
                    库存换算　
                    {Object.entries(catalog[edit.sku].units)
                      .map(
                        ([key, value]) =>
                          '1 ' + key + ' = ' + value + ' ' + Object.keys(catalog[edit.sku].units).at(-1),
                      )
                      .join('，')}
                  </p>
                )}
                {pending && (
                  <div className="bottom">
                    <button
                      onClick={() => {
                        setEdit({ ...edit, qty: selected.qty, unit: selected.unit, price: selected.price })
                        setPrice((selected.price / 100).toFixed(2))
                      }}
                    >
                      还原原文数值
                    </button>
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() => {
                        if (
                          !Number.isInteger(edit.qty) ||
                          edit.qty < 1 ||
                          edit.qty > 99999 ||
                          !/^\d{1,6}(\.\d{1,2})?$/.test(price) ||
                          +price <= 0
                        ) {
                          setError('请输入正整数数量和最多两位小数的正单价。')
                          return
                        }
                        update(
                          'save',
                          fields.map((f, j) =>
                            j === sel ? { ...edit, price: Math.round(Number(price) * 100) } : f,
                          ),
                        )
                      }}
                    >
                      保存并校验
                    </button>
                  </div>
                )}
              </>
            )}
            {modal === 'model' && (
              <>
                <div className="subhead">
                  <b>{order.mode}</b>
                  <span>{order.elapsed} ms</span>
                </div>
                <p className="hint">
                  本地解析器读取表格数值，用字符 TF-IDF 和逻辑回归把品名映射到 6
                  类办公用品。下方分数表示本地模型对各个候选商品的相对偏好，不能用来衡量字段准确率。
                </p>
                {order.scenario === '单位误读' && (
                  <p className="quote">
                    演示故障：第 1 行在识别后故意将“箱”替换为“包”，用来验证单位冲突能否被拦截。
                  </p>
                )}
                <h3>
                  第 {sel + 1} 行 · {selected.name}
                </h3>
                {selected.options.map((o) => (
                  <div key={o.code} className="prob">
                    <span>{catalog[o.code].name}</span>
                    <progress max="100" value={o.score} />
                    <b>{o.score.toFixed(1)}%</b>
                  </div>
                ))}
                <p className="hint">
                  模型不能直接写入订单。后端对照原文检查数量、单位、单价与金额，再核对商品档案里的包装关系。
                </p>
                <div className="bottom">
                  <button className="primary" onClick={() => showEdit(sel)}>
                    核对本行
                  </button>
                </div>
              </>
            )}
            {modal === 'return' && (
              <>
                <p>退回后不生成草稿。收到补件后可使用同一客户和单号重新导入。</p>
                <label>
                  退回原因
                  <textarea
                    rows={4}
                    maxLength={160}
                    placeholder="请填写需要客户核对的内容"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                </label>
                <div className="bottom">
                  <button onClick={close}>取消</button>
                  <button
                    disabled={busy || !reason.trim()}
                    className="primary"
                    onClick={() => update('return')}
                  >
                    确认退回
                  </button>
                </div>
              </>
            )}
            {modal === 'approve' && (
              <>
                <b>{order.customer}</b>
                <p className="hint">
                  {order.po} · 共 {fields.length} 项。请确认商品与库存换算。
                </p>
                {fields.map((f, i) => {
                  const item = catalog[f.sku]
                  return (
                    <div className="summary" key={i}>
                      <span>{item.name}</span>
                      <span>
                        {f.qty} {f.unit} → {item.units[f.unit] * f.qty} {Object.keys(item.units).at(-1)}
                      </span>
                      <b>¥{cash(f.price * f.qty)}</b>
                    </div>
                  )
                })}
                <div className="bottom">{showAmount}</div>
                <p className="hint">审核通过后将锁定此单，仅生成销售订单草稿，不扣减库存。</p>
                <div className="bottom">
                  <button onClick={close}>返回核对</button>
                  <button className="primary" disabled={busy} onClick={() => update('approve')}>
                    确认生成草稿
                  </button>
                </div>
              </>
            )}
            {modal === 'draft' && current && (
              <>
                <div className="subhead">
                  <b>{current.no}</b>
                  <span className="link">
                    <CircleCheck />
                    已保存
                  </span>
                </div>
                <p>
                  {order.customer}　·　{order.po}
                </p>
                {current.rows.map((r, i) => (
                  <div key={i} className="summary">
                    <span>
                      {r.name}
                      <small>{r.sku}</small>
                    </span>
                    <span>
                      {r.pieces} {r.base}
                    </span>
                    <b>¥{cash(r.amount)}</b>
                  </div>
                ))}
                <div className="bottom">{showAmount}</div>
                <div className="bottom">
                  <button onClick={() => saveFile(current)}>
                    <Download />
                    导出 CSV
                  </button>
                  {nextPending ? (
                    <button className="primary" onClick={() => selectOrder(nextPending)}>
                      下一张待审
                      <ArrowRight />
                    </button>
                  ) : (
                    <button className="primary" onClick={() => goto(1)}>
                      查看草稿列表
                    </button>
                  )}
                </div>
              </>
            )}
            {error && (
              <div className="error" role="alert">
                {error}
              </div>
            )}
            {(jump || modal === 'conflict') && (
              <div className="bottom">
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => {
                      await refresh(jump || order.id)
                    })
                  }
                >
                  {jump ? '查看已有单据' : '载入最新版本'}
                </button>
              </div>
            )}
          </div>
        </div>
      </dialog>
      {toast && !modal && (
        <div className="toast" role="status">
          <Check />
          {toast}
        </div>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
