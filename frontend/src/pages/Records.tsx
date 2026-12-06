import { useEffect, useState } from 'react'
import { Loading, PageHeader } from '../ui'

interface Side { stake: number; payout: number | null; roi: number | null; hits?: unknown[]; note?: string; bought_at?: string; budget?: number }
interface Row { id: string; kind: 'G1' | 'WIN5'; name: string; grade: string; date: string; status: string; order: number[]; ai: Side | null; me: Side | null; local?: boolean }
interface Res { rows: Row[]; note: string }
type Local = { mine: Record<string, { stake: number; payout: number }>; extra: { id: string; kind: 'G1' | 'WIN5'; name: string; date: string }[] }

const KEY = 'records-local'
const yen = (v: number | null | undefined) => v == null ? '—' : `${v.toLocaleString()}円`
const roiOf = (s: number, p: number | null) => (s && p != null ? Math.round((p / s) * 1000) / 10 : null)
const roiColor = (r: number | null) => r == null ? 'text-slate-400' : r >= 100 ? 'text-emerald-600' : 'text-rose-600'

function loadLocal(): Local {
  try { const v = JSON.parse(localStorage.getItem(KEY) || ''); return { mine: v.mine || {}, extra: v.extra || [] } } catch { return { mine: {}, extra: [] } }
}

function hitText(h: unknown): string {
  if (typeof h === 'string') return h
  const x = h as { type: string; sel: number[]; amount: number; payout: number }
  return `${x.type} ${x.sel.join(x.type === '馬単' || x.type === '3連単' ? '→' : '-')}（${x.amount.toLocaleString()}円→${x.payout.toLocaleString()}円）`
}

function Total({ label, rows, who, kind }: { label: string; rows: Row[]; who: 'ai' | 'me'; kind?: 'G1' | 'WIN5' }) {
  let s = 0, p = 0, n = 0, hit = 0
  for (const r of rows) {
    const x = r[who]
    if ((kind && r.kind !== kind) || !x || x.payout == null) continue
    s += x.stake; p += x.payout; n++; if (x.payout > 0) hit++
  }
  const roi = roiOf(s, p)
  return (
    <div className="card p-3">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className={`text-2xl font-black ${roiColor(roi)}`}>{roi == null ? '—' : `${roi}%`}</div>
      <div className="text-[11px] text-slate-500 leading-snug">{n}レース・的中 {n ? `${hit}/${n}（${Math.round(hit / n * 100)}%）` : '—'}<br />{yen(s)} → {yen(p)}（{p - s >= 0 ? '+' : ''}{(p - s).toLocaleString()}円）</div>
    </div>
  )
}

export default function Records() {
  const [res, setRes] = useState<Res | null>(null)
  const [err, setErr] = useState('')
  const [local, setLocal] = useState<Local>(loadLocal)
  const [edit, setEdit] = useState<string | null>(null)
  const [form, setForm] = useState({ stake: '', payout: '' })
  const [add, setAdd] = useState({ name: '', date: '', kind: 'G1' as 'G1' | 'WIN5', stake: '', payout: '' })
  const [addOpen, setAddOpen] = useState(false)

  useEffect(() => {
    fetch('/api/records', { cache: 'no-store' }).then(r => r.json()).then(setRes).catch(() => setErr('成績を読み込めませんでした'))
  }, [])
  const save = (l: Local) => { setLocal(l); localStorage.setItem(KEY, JSON.stringify(l)) }

  if (err) return <div className="card p-6 text-sm text-rose-700">{err}</div>
  if (!res) return <Loading />

  const rows: Row[] = [
    ...res.rows,
    ...local.extra.map(e => ({ id: e.id, kind: e.kind, name: e.name, grade: '', date: e.date, status: '確定', order: [], ai: null, me: null, local: true })),
  ].map(r => {
    const m = local.mine[r.id]
    if (!m) return r
    return { ...r, me: { ...(r.me || {}), stake: m.stake, payout: m.payout, roi: roiOf(m.stake, m.payout), note: r.me ? '画面で修正した値' : '画面で入力した値' } }
  }).sort((a, b) => b.date.localeCompare(a.date))

  const startEdit = (r: Row) => { setEdit(r.id); setForm({ stake: String(r.me?.stake ?? ''), payout: String(r.me?.payout ?? '') }) }
  const commit = (id: string) => {
    const stake = parseInt(form.stake.replace(/[,円\s]/g, ''), 10), payout = parseInt(form.payout.replace(/[,円\s]/g, ''), 10)
    if (!(stake > 0) || !(payout >= 0)) return
    save({ ...local, mine: { ...local.mine, [id]: { stake, payout } } }); setEdit(null)
  }
  const clear = (r: Row) => {
    const mine = { ...local.mine }; delete mine[r.id]
    save({ mine, extra: r.local ? local.extra.filter(e => e.id !== r.id) : local.extra })
  }
  const addRow = () => {
    const stake = parseInt(add.stake.replace(/[,円\s]/g, ''), 10), payout = parseInt(add.payout.replace(/[,円\s]/g, ''), 10)
    if (!add.name || !add.date || !(stake > 0) || !(payout >= 0)) return
    const id = `local_${Date.now()}`
    save({ mine: { ...local.mine, [id]: { stake, payout } }, extra: [...local.extra, { id, kind: add.kind, name: add.name, date: add.date }] })
    setAdd({ name: '', date: '', kind: 'G1', stake: '', payout: '' }); setAddOpen(false)
  }

  return (
    <div className="space-y-4">
      <PageHeader title="成績（回収率）" sub="G1ごとに、AIの買い目と自分の購入の 的中・回収率 を記録します" />

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <Total label="AI（G1）" rows={rows} who="ai" kind="G1" />
        <Total label="自分（G1）" rows={rows} who="me" kind="G1" />
        <Total label="自分（WIN5）" rows={rows} who="me" kind="WIN5" />
        <Total label="自分（合計）" rows={rows} who="me" />
      </div>
      <div className="text-[11px] text-slate-500 leading-relaxed px-1">{res.note} 回収率は 払戻÷購入額。100%を超えると黒字です。レース数が少ないうちは、運による上下が大きいので参考程度に見てください。</div>

      {rows.map(r => {
        const ai = r.ai, me = r.me
        return (
          <div key={r.id} className="card p-4 space-y-3">
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${r.kind === 'WIN5' ? 'bg-amber-100 text-amber-800' : 'bg-indigo-100 text-indigo-800'}`}>{r.kind === 'WIN5' ? 'WIN5' : (r.grade || 'G1')}</span>
              <span className="font-extrabold">{r.name}</span>
              <span className="text-xs text-slate-500">{r.date.replaceAll('-', '.')}</span>
              <span className="text-xs text-slate-500">{r.status}{r.order.length ? `：${r.order.join('→')}` : ''}</span>
            </div>
            <div className="grid sm:grid-cols-2 gap-2">
              {r.kind === 'G1' && (
                <div className="rounded-lg bg-slate-50 p-3">
                  <div className="text-[11px] text-slate-500">AIの買い目（結論の配分）</div>
                  {ai ? <>
                    <div className="flex items-baseline gap-2"><span className={`text-xl font-black ${roiColor(ai.roi)}`}>{ai.roi == null ? '—' : `${ai.roi}%`}</span><span className="text-xs text-slate-600">{yen(ai.stake)} → {yen(ai.payout)}</span></div>
                    {ai.hits && ai.hits.length > 0 ? <ul className="text-[11px] text-slate-600 mt-1 space-y-0.5">{ai.hits.map((h, i) => <li key={i}>的中 {hitText(h)}</li>)}</ul> : ai.payout === 0 ? <div className="text-[11px] text-slate-500 mt-1">的中なし</div> : null}
                  </> : <div className="text-xs text-slate-400 mt-1">このレースはAIの買い目がありません</div>}
                </div>
              )}
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="flex items-center justify-between">
                  <div className="text-[11px] text-slate-500">自分の購入</div>
                  {edit !== r.id && <div className="flex gap-2">
                    <button onClick={() => startEdit(r)} className="text-[11px] text-indigo-600 font-bold">{me ? '修正' : '入力'}</button>
                    {local.mine[r.id] && <button onClick={() => clear(r)} className="text-[11px] text-slate-400">{r.local ? '削除' : '元に戻す'}</button>}
                  </div>}
                </div>
                {edit === r.id ? (
                  <div className="mt-1 space-y-1.5">
                    <label className="flex items-center gap-2 text-xs">購入額<input inputMode="numeric" value={form.stake} onChange={e => setForm({ ...form, stake: e.target.value })} className="flex-1 border rounded px-2 py-1" placeholder="例 30000" /></label>
                    <label className="flex items-center gap-2 text-xs">払戻額<input inputMode="numeric" value={form.payout} onChange={e => setForm({ ...form, payout: e.target.value })} className="flex-1 border rounded px-2 py-1" placeholder="外れは 0" /></label>
                    <div className="flex gap-2"><button onClick={() => commit(r.id)} className="text-xs bg-indigo-600 text-white rounded px-3 py-1 font-bold">保存</button><button onClick={() => setEdit(null)} className="text-xs text-slate-500">やめる</button></div>
                  </div>
                ) : me ? <>
                  <div className="flex items-baseline gap-2"><span className={`text-xl font-black ${roiColor(me.roi)}`}>{me.roi == null ? '—' : `${me.roi}%`}</span><span className="text-xs text-slate-600">{yen(me.stake)} → {yen(me.payout)}</span></div>
                  {me.hits && me.hits.length > 0 && <ul className="text-[11px] text-slate-600 mt-1">{me.hits.map((h, i) => <li key={i}>{hitText(h)}</li>)}</ul>}
                  {me.note && <div className="text-[10px] text-slate-400 mt-0.5">{me.note}{me.bought_at ? `（${me.bought_at}）` : ''}</div>}
                </> : <div className="text-xs text-slate-400 mt-1">未記録（「入力」から購入額と払戻額を入れられます）</div>}
              </div>
            </div>
            {r.kind === 'G1' && ai?.roi != null && me?.roi != null && (
              <div className="text-xs text-slate-600">この回は <b>{me.roi > ai.roi ? '自分' : me.roi < ai.roi ? 'AI' : '同じ'}</b> の方が回収率が上（差 {Math.abs(Math.round((me.roi - ai.roi) * 10) / 10)}ポイント）</div>
            )}
          </div>
        )
      })}

      <div className="card p-4 space-y-2">
        <button onClick={() => setAddOpen(!addOpen)} className="text-sm font-bold text-indigo-600">{addOpen ? '− 閉じる' : '＋ 一覧にないレースの購入を追加'}</button>
        {addOpen && (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <input value={add.name} onChange={e => setAdd({ ...add, name: e.target.value })} className="border rounded px-2 py-1 col-span-2" placeholder="レース名（例 有馬記念）" />
            <input type="date" value={add.date} onChange={e => setAdd({ ...add, date: e.target.value })} className="border rounded px-2 py-1" />
            <select value={add.kind} onChange={e => setAdd({ ...add, kind: e.target.value as 'G1' | 'WIN5' })} className="border rounded px-2 py-1"><option value="G1">G1</option><option value="WIN5">WIN5</option></select>
            <input inputMode="numeric" value={add.stake} onChange={e => setAdd({ ...add, stake: e.target.value })} className="border rounded px-2 py-1" placeholder="購入額" />
            <input inputMode="numeric" value={add.payout} onChange={e => setAdd({ ...add, payout: e.target.value })} className="border rounded px-2 py-1" placeholder="払戻額（外れは0）" />
            <button onClick={addRow} className="col-span-2 bg-indigo-600 text-white rounded py-1.5 font-bold">追加</button>
          </div>
        )}
        <div className="text-[11px] text-slate-500">画面で入力・修正した値はこの端末（ブラウザ）に保存されます。別の端末にも残したいときは、Claudeに購入内容を伝えてもらえればサーバー側に記録します。</div>
      </div>
    </div>
  )
}
