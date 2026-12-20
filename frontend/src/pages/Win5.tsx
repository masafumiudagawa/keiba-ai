import { useEffect, useState } from 'react'
import { Bar, Loading, PageHeader } from '../ui'

interface Horse { no: number; name: string; jockey: string; weight: string; odds: number; pop: number; prob: number; share: number; value: number; mark: string; market_prob: number; data_prob: number | null; recent: string; notes: string[]; past?: { date: string; venue: string; rank: number | null; class_name: string; surface: string; distance: number; field?: number | null; pop: number | null; jockey?: string; margin: number | null; last3f: number | null; passing?: number[] }[]; profile?: Profile; expert?: { expert?: string; training?: string; note?: string } | null }
type Rec = { n: number; rec: string } | null
interface Profile { kg?: number | null; runs?: number; style?: string; pos_avg?: number; led?: number; rec_surface?: Rec; rec_dist?: Rec; rec_venue?: Rec; rec_all?: string; gap_days?: number; dist_change?: number; surface_change?: string; class_change?: string; best3f?: number; margin_avg3?: number }
interface Leg { leg: number; race_id: string; label: string; post_time: string; cond?: { surface?: string; distance?: number; name?: string; level?: number }; track?: string; weather?: string; odds_at: string; pace?: string; sources?: string[]; winner: string | null; fav_odds: number | null; horses: Horse[]; picked?: number[]; picked_prob?: number }
interface PlanRes { available: boolean; counts: number[]; tickets: number; stake: number; hit_prob: number; profit_prob: number; expected_return: number; payout_min: number; payout_median: number; payout_max: number; er_target?: { target: number; feasible: boolean; max_er?: number } | null }
interface CurveRow { budget: number; stake: number; tickets: number; counts: number[]; hit_prob: number; profit_prob: number; expected_return: number; payout_median: number; er_target?: { feasible: boolean } | null }
interface Fade { leg: number; fav: number; fav_odds: number; fav_prob: number; covered: boolean; others: number; if_win: { hit_prob: number; payout_median: number } | null; if_lose: { hit_prob: number; payout_median: number } | null }
interface PayoutModel { sales: number; take: number; adj: number; max: number; carry: number }
interface Res { payout_model?: PayoutModel; saved_ticket?: { picks: number[][]; tickets: number; stake: number; bought_at: string; note?: string } | null; tabs?: string[]; basis?: string; w_market?: number; available: boolean; reason?: string; date: string; carryover: number; objective: string; plan: PlanRes; legs: Leg[]; curve: CurveRow[]; assumed_sales: number; fetched_at: string; fade?: Fade[]; fade_alt?: (PlanRes & { sets: number[][] }) | null; fade_hedge?: PlanRes | null; hedge?: boolean; result?: { remaining: number[]; votes: number | null; payout: number | null; hit_votes: number | null; decided: number } }

const PRESETS = [10000, 30000, 50000, 100000]
type Mine = { picks: number[][]; bought: boolean; saved_at: string }

// 自分の買い目の 的中率・回収率（期待回収）・配当の目安。サーバーの計算式（win5._evaluate）と同じ
function evalTicket(legs: Leg[], picks: number[][], pm: PayoutModel, key: 'prob' | 'market_prob' | 'data_prob') {
  let combos: { p: number; v: number }[] = [{ p: 1, v: 1 }]
  legs.forEach((l, i) => {
    const sel = l.horses.filter(h => picks[i]?.includes(h.no))
    const tot = l.winner ? 1 : l.horses.reduce((t, h) => t + ((h[key] as number | null) ?? 0), 0) || 1
    const next: { p: number; v: number }[] = []
    for (const c of combos) for (const h of sel) {
      const p = l.winner ? (String(h.no) === l.winner ? 1 : 0) : (((h[key] as number | null) ?? 0) / tot)
      next.push({ p: c.p * p, v: c.v * Math.max(h.share, 1e-6) })
    }
    combos = next
  })
  const stake = combos.length * 100
  let hit = 0, ev = 0, profit = 0
  const pays: { p: number; pay: number }[] = []
  for (const c of combos) {
    const votes = pm.sales / 100 * c.v
    const pay = Math.min(pm.adj * (pm.sales * pm.take + pm.carry) / Math.max(votes, 1e-9), pm.max)
    hit += c.p; ev += c.p * pay; if (pay >= stake) profit += c.p
    pays.push({ p: c.p, pay })
  }
  pays.sort((a, b) => a.pay - b.pay)
  let cum = 0, med = 0
  for (const x of pays) { cum += x.p; if (cum >= hit / 2) { med = x.pay; break } }
  return { hit, er: stake ? ev / stake : 0, profit, med, min: pays.length ? pays[0].pay : 0 }
}
const yen = (n: number) => `¥${Math.round(n).toLocaleString()}`
const man = (n: number) => n >= 1e8 ? `${(n / 1e8).toFixed(1)}億円` : n >= 1e4 ? `${Math.round(n / 1e4).toLocaleString()}万円` : `${Math.round(n).toLocaleString()}円`
const MARK_NEXT: Record<string, string> = { '': 'A', A: 'B', B: 'X', X: '' }
const MARK_LABEL: Record<string, string> = { A: '◎', B: '○', X: '×' }
const ls = {
  get<T>(k: string, d: T): T { try { const v = localStorage.getItem(`win5-${k}`); return v ? JSON.parse(v) : d } catch { return d } },
  set(k: string, v: unknown) { try { localStorage.setItem(`win5-${k}`, JSON.stringify(v)) } catch { /* noop */ } },
}

// 展開メモ：長いので3行で折りたたむ
function PaceNote({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  const long = text.length > 120
  return (
    <div className="px-4 py-2 text-[11px] text-slate-700 bg-violet-50/60 border-b border-violet-100 leading-relaxed">
      <b className="text-violet-800 mr-1">展開予想</b>
      <span style={open || !long ? undefined : { display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{text.replace(/\s*【([^】]{1,12})】\s*/g, '　◆$1：')}</span>
      {long && <button onClick={() => setOpen(!open)} className="text-[10px] font-semibold text-brand-700 mt-0.5">{open ? '閉じる' : '続きを読む'}</button>}
    </div>
  )
}

const STYLE_COLOR: Record<string, string> = { 逃げ: 'bg-rose-100 text-rose-700', 先行: 'bg-amber-100 text-amber-800', 差し: 'bg-sky-100 text-sky-700', 追込: 'bg-indigo-100 text-indigo-700' }
const gapLabel = (d?: number) => d == null ? '' : d <= 9 ? '連闘' : d < 180 ? `中${Math.max(1, Math.round(d / 7) - 1)}週` : `${Math.round(d / 30)}か月ぶり`
const recCls = (r: string) => r.startsWith('0-0-0') ? 'text-slate-400' : Number(r.split('-')[0]) > 0 ? 'text-rose-600 font-bold' : 'text-slate-700'

// 各馬の判断材料（近5走から作った数字）
function ProfileChips({ p, cond }: { p?: Profile; cond?: Leg['cond'] }) {
  if (!p || !p.runs) return null
  const sf = cond?.surface === 'ダ' ? 'ダート' : cond?.surface || ''
  const items: [string, string, string?][] = []
  if (p.rec_surface) items.push([`${sf}`, p.rec_surface.rec])
  if (p.rec_dist) items.push([`${cond?.distance ?? ''}m前後`, p.rec_dist.rec])
  if (p.rec_venue) items.push(['この競馬場', p.rec_venue.rec])
  return (
    <span className="flex flex-wrap items-center gap-1 mt-0.5 font-normal text-[9.5px]">
      {p.style && <span className={`rounded px-1 font-bold ${STYLE_COLOR[p.style] || 'bg-slate-100'}`} title={`近走の1コーナーの位置の平均（前から${Math.round((p.pos_avg ?? 0) * 100)}%）。逃げた回数 ${p.led ?? 0}`}>{p.style}{p.led ? `（逃げ${p.led}回）` : ''}</span>}
      {p.kg != null && <span className="rounded bg-slate-100 px-1 text-slate-600">斤量{p.kg}</span>}
      {p.gap_days != null && <span className={`rounded px-1 ${p.gap_days >= 90 ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>{gapLabel(p.gap_days)}</span>}
      {p.class_change && p.class_change !== '同格' && <span className={`rounded px-1 ${p.class_change === '昇級' ? 'bg-orange-100 text-orange-800' : 'bg-emerald-100 text-emerald-800'}`}>{p.class_change}</span>}
      {p.surface_change && <span className="rounded bg-orange-100 text-orange-800 px-1">{p.surface_change}</span>}
      {p.dist_change ? <span className="rounded bg-slate-100 px-1 text-slate-600">距離{p.dist_change > 0 ? '+' : ''}{p.dist_change}m</span> : null}
      {p.best3f != null && <span className="rounded bg-slate-100 px-1 text-slate-600" title="近5走で一番速い上がり3ハロン">最速上がり{p.best3f}</span>}
      {items.length > 0 && <span className="text-slate-500">近{p.runs}走の成績{items.map(([k, r]) => <span key={k} className="ml-1">{k} <span className={`font-mono ${recCls(r)}`}>{r}</span></span>)}</span>}
    </span>
  )
}

// レースの判断材料のまとめ（混戦度・脚質の並び・予想と調教の注目・データとオッズのずれ）
function RaceSummary({ l }: { l: Leg }) {
  const hs = [...l.horses].sort((a, b) => b.market_prob - a.market_prob)
  let cum = 0, n50 = 0, n80 = 0
  for (const h of hs) { cum += h.market_prob; if (!n50 && cum >= 0.5) n50 = hs.indexOf(h) + 1; if (!n80 && cum >= 0.8) { n80 = hs.indexOf(h) + 1; break } }
  const top = hs[0]?.market_prob ?? 0
  const level = top >= 0.4 ? ['堅い', 'text-emerald-700'] : n80 >= 8 || top < 0.18 ? ['大混戦', 'text-rose-600'] : n80 >= 6 ? ['混戦', 'text-amber-700'] : ['標準', 'text-slate-700']
  const st: Record<string, number[]> = { 逃げ: [], 先行: [], 差し: [], 追込: [] }
  l.horses.forEach(h => { const s = h.profile?.style; if (s && st[s]) st[s].push(h.no) })
  const front = st['逃げ'].length + st['先行'].length
  const known = Object.values(st).reduce((a, x) => a + x.length, 0)
  const paceHint = !known ? '' : st['逃げ'].length >= 2 || front / known >= 0.55 ? '前に行きたい馬が多い → ペースが速くなりやすく、差し・追込に向く形' : st['逃げ'].length === 0 && front / known <= 0.3 ? '逃げ馬不在 → ペースが落ちやすく、前に付けた馬が有利になりやすい形' : st['逃げ'].length === 1 ? `逃げ候補は${st['逃げ'][0]}番だけ → 単騎で楽に逃げられる可能性` : ''
  const honmei = l.horses.filter(h => /本紙◎|最終印◎|◎/.test(h.expert?.expert || '')).map(h => h.no)
  const trainA = l.horses.filter(h => /^A/.test(h.expert?.training || '')).map(h => h.no)
  const diff = l.horses.filter(h => h.data_prob != null && (h.data_prob > h.market_prob * 1.3 || h.data_prob < h.market_prob * 0.7) && h.market_prob >= 0.02)
  return (
    <div className="px-4 py-2 text-[11px] text-slate-700 bg-slate-50 border-b border-slate-100 space-y-1 leading-relaxed">
      <div><b className="text-slate-500 mr-1">条件</b>{l.cond?.surface === 'ダ' ? 'ダート' : l.cond?.surface}{l.cond?.distance}m・{l.horses.length}頭立て
        <b className="text-slate-500 ml-3 mr-1">混戦度</b><b className={level[1]}>{level[0]}</b>
        <span className="text-slate-500">（1番人気の勝率{Math.round(top * 100)}%・上位{n50}頭で50%・上位{n80}頭で80%）</span></div>
      {known > 0 && <div><b className="text-slate-500 mr-1">脚質の並び</b>{Object.entries(st).filter(([, v]) => v.length).map(([k, v]) => <span key={k} className="mr-2"><span className={`rounded px-1 font-bold ${STYLE_COLOR[k]}`}>{k}</span> {v.join('・')}</span>)}
        {paceHint && <div className="text-violet-700">{paceHint}</div>}</div>}
      {(honmei.length > 0 || trainA.length > 0) && <div>
        {honmei.length > 0 && <span className="mr-3"><b className="text-slate-500 mr-1">◎を打たれた馬</b>{honmei.join('・')}</span>}
        {trainA.length > 0 && <span><b className="text-slate-500 mr-1">調教A評価</b>{trainA.join('・')}</span>}</div>}
      {diff.length > 0 && <div><b className="text-slate-500 mr-1">データとオッズのずれ</b>{diff.map(h => <span key={h.no} className={`mr-2 ${h.data_prob! > h.market_prob ? 'text-emerald-700' : 'text-rose-600'}`}>{h.no}番 オッズ{Math.round(h.market_prob * 100)}%→データ込み{Math.round(h.data_prob! * 100)}%</span>)}
        <span className="text-slate-400">（参考。検証ではデータ込みはオッズを上回れていません）</span></div>}
    </div>
  )
}

export default function Win5() {
  const [budget, setBudget] = useState<number>(() => ls.get('budget', 30000))
  const [input, setInput] = useState(String(budget))
  const [objective, setObjective] = useState<string>(() => ls.get('objective', 'profit'))
  const [basis, setBasis] = useState<string>(() => ls.get('basis3', 'blend'))
  const [day, setDay] = useState('')   // 空 = 自動（今日、無ければ次の開催）。土日2回ある週は切り替え
  const [marks, setMarks] = useState<Record<string, string>>({})
  const [hedge, setHedge] = useState<boolean>(() => ls.get('hedge', false))
  const [mine, setMineState] = useState<Mine | null>(null)
  const [pastOpen, setPastOpen] = useState<Record<string, boolean>>({})
  const [res, setRes] = useState<Res | null>(null)
  const [err, setErr] = useState('')
  const [tick, setTick] = useState(0)
  const [copied, setCopied] = useState(false)
  const [memoOpen, setMemoOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  // 自分の買い目（日付ごとに保存。オッズやレース結果で勝手に変わらない）。
  // サーバーにも保存して、スマホで決めた買い目をPCでも見られるようにする（新しく保存したほうが勝つ）
  const [synced, setSynced] = useState('')
  const postMine = (d: string, m: Mine | null, ts: number) =>
    fetch('/api/win5/mine', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ date: d, mine: m, updated_at: ts }) })
      .then(r => { if (r.ok) setSynced(new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })) }).catch(() => {})
  useEffect(() => {
    if (!day) return
    let m = ls.get<Mine | null>(`mine-${day}`, null)
    const old = ls.get<{ date: string; picks: number[][] } | null>('bought', null)
    if (!m && old && old.date === day) m = { picks: old.picks, bought: true, saved_at: '' }
    setMineState(m)
    setSynced('')
    let alive = true
    const sync = () => fetch(`/api/win5/mine?date=${day}`, { cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(j => {
      if (!alive || !j) return
      const st = j.stored as { mine: Mine | null; updated_at: number } | null
      const lts = ls.get<number>(`mine-ts-${day}`, 0)
      const lm = ls.get<Mine | null>(`mine-${day}`, null) ?? m
      // 別の端末で新しく保存された、またはこの端末の分が同期前の古い保存（時刻なし）→ サーバーの分に合わせる
      if (st && (st.updated_at > lts || (lts === 0 && JSON.stringify(st.mine) !== JSON.stringify(lm)))) {
        ls.set(`mine-${day}`, st.mine); ls.set(`mine-ts-${day}`, st.updated_at); setMineState(st.mine)
        setSynced(new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }))
      } else if ((!st && lm) || (st && st.updated_at < lts)) {
        postMine(day, lm, lts)                    // サーバーに無い・古い → 手元の分を送り直す
      } else {
        setSynced(new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' }))
      }
    }).catch(() => {})
    sync()
    const iv = setInterval(sync, 30 * 1000)
    const onVis = () => { if (document.visibilityState === 'visible') sync() }
    document.addEventListener('visibilitychange', onVis)
    window.addEventListener('focus', onVis)
    return () => { alive = false; clearInterval(iv); document.removeEventListener('visibilitychange', onVis); window.removeEventListener('focus', onVis) }
  }, [day])
  const saveMine = (m: Mine | null) => {
    const ts = Date.now()
    setMineState(m); ls.set(`mine-${day}`, m); ls.set(`mine-ts-${day}`, ts)
    postMine(day, m, ts)
  }

  useEffect(() => { const iv = setInterval(() => setTick(x => x + 1), 3 * 60 * 1000); return () => clearInterval(iv) }, [])
  const marksParam = Object.entries(marks).map(([k, v]) => `${k}:${v}`).join(',')
  useEffect(() => {
    let alive = true
    setErr('')
    setBusy(true)
    fetch(`/api/win5?date=${day}&budget=${budget}&objective=${objective}&min_er=1&basis=${basis}&hedge=${hedge ? 1 : 0}&marks=${encodeURIComponent(marksParam)}`, { cache: 'no-store' })
      .then(r => r.ok ? r.json() : r.json().then(j => Promise.reject(j.detail || r.statusText)))
      .then(d => {
        if (!alive) return; setRes(d); if (!day && d.date) { setDay(d.date); setMarks(ls.get(`marks-${d.date}`, {})) }
        // もう一方の土台（オッズのみ／データ＋オッズ）も先に計算させておき、切り替えをすぐ表示する
        if (day) fetch(`/api/win5?date=${day}&budget=${budget}&objective=${objective}&min_er=1&basis=${basis === 'blend' ? 'market' : 'blend'}&hedge=${hedge ? 1 : 0}&marks=${encodeURIComponent(marksParam)}`).catch(() => {})
      })
      .catch(e => { if (alive) setErr(String(e)) })
      .finally(() => { if (alive) setBusy(false) })
    return () => { alive = false }
  }, [day, budget, objective, basis, marksParam, tick, hedge])

  const cycle = (leg: number, no: number) => setMarks(m => {
    const k = `${leg}-${no}`
    const nv = MARK_NEXT[m[k] || '']
    const next = { ...m }; if (nv) next[k] = nv; else delete next[k]
    ls.set(`marks-${day}`, next); return next
  })
  const applyBudget = (b: number) => { const v = Math.max(100, Math.round(b / 100) * 100); setBudget(v); setInput(String(v)); ls.set('budget', v) }

  if (err) return <div className="card p-6 text-sm text-rose-700">WIN5のデータを取得できませんでした：{err}</div>
  if (!res) return <Loading />
  if (!res.available) return <div className="card p-6 text-sm text-slate-600">{res.reason || 'WIN5のデータがありません'}</div>
  const pl = res.plan
  const legs = res.legs
  const st0 = res.saved_ticket && res.saved_ticket.picks?.length === legs.length ? res.saved_ticket : null
  const mineEff: Mine | null = mine || (st0 ? { picks: st0.picks, bought: true, saved_at: `${st0.bought_at} 購入（記録済み）` } : null)
  const myPicks = mineEff?.picks && mineEff.picks.length === legs.length ? mineEff.picks : null
  const pm = res.payout_model
  const myEval = myPicks && pm ? (['prob', 'market_prob', 'data_prob'] as const).map(k => evalTicket(legs, myPicks, pm, k)) : null
  const myTickets = myPicks ? myPicks.reduce((a, p) => a * p.length, 1) : 0
  const myHit = myPicks ? legs.reduce((a, l, i) => a * l.horses.filter(h => myPicks[i].includes(h.no)).reduce((t, h) => t + h.prob, 0), 1) : 0
  const boughtToday = mineEff?.bought && myPicks ? { picks: myPicks, stake: myTickets * 100 } : null
  const ticketText = legs.map((l, i) => `${l.label.split(' ')[0]}: ${(myPicks?.[i] || l.picked || []).join(',')}`).join('\n')
  const nowStr = () => new Date().toLocaleString('ja-JP', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  const makeMine = () => saveMine({ picks: legs.map(l => [...(l.picked || [])].sort((a, b) => a - b)), bought: false, saved_at: nowStr() })
  const toggleMine = (i: number, no: number) => {
    if (mineEff?.bought) return
    const base = myPicks || legs.map(l => [...(l.picked || [])])
    const picks = base.map((p, j) => j !== i ? p : p.includes(no) ? p.filter(x => x !== no) : [...p, no].sort((a, b) => a - b))
    saveMine({ picks, bought: false, saved_at: nowStr() })
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(`WIN5 ${res.date}\n${ticketText}\n${myPicks ? myTickets : pl.tickets}点 ${yen(myPicks ? myTickets * 100 : pl.stake)}`); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { /* noop */ }
  }
  // 購入済みなら、確定したレースで生き残っているか
  const status = boughtToday ? legs.map((l, i) => l.winner == null ? 'wait' : boughtToday.picks[i]?.includes(Number(l.winner)) ? 'hit' : 'miss') : []
  const dead = status.includes('miss')
  const decided = legs.filter(l => l.winner != null).length
  const allDone = decided === legs.length && legs.length > 0
  const rs = res.result

  return (
    <div className="space-y-4">
      {busy && (
        <div className="fixed bottom-4 right-4 z-50 rounded-full bg-slate-900/90 text-white text-xs font-bold px-4 py-2 shadow-lg flex items-center gap-2">
          <span className="inline-block w-3 h-3 rounded-full border-2 border-white/40 border-t-white animate-spin" />
          最新のオッズで計算し直しています…
        </div>
      )}
      <PageHeader title={`WIN5（${res.date.replaceAll('-', '.')}）`}
        sub="5レースの1着をすべて当てる馬券。予算内（1点100円）で「当たる確率」が一番高くなる頭数の組み合わせを探します"
        right={<div className="text-[10px] text-slate-400 text-right">オッズ {legs[0]?.odds_at?.slice(11, 16) || res.fetched_at.slice(11)} 時点・3分ごとに更新<br />キャリーオーバー {res.carryover ? man(res.carryover) : 'なし'}</div>} />

      {(res.tabs?.length ?? 0) > 1 && (
        <div className="card p-3 flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold text-slate-500">今週は{res.tabs!.length}回</span>
          <div className="seg">
            {res.tabs!.map(d => {
              const w = '日月火水木金土'[new Date(d + 'T00:00:00+09:00').getDay()]
              return <button key={d} onClick={() => { setRes(null); setDay(d); setMarks(ls.get(`marks-${d}`, {})) }} className={`seg-item ${res.date === d ? 'seg-active' : ''}`}>{Number(d.slice(5, 7))}/{Number(d.slice(8))}（{w}）</button>
            })}
          </div>
          <span className="text-[11px] text-slate-400">印は回ごとに別々に保存されます</span>
        </div>
      )}

      {/* 予算と目的 */}
      <div className="card p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold text-slate-500">予算</span>
          <div className="seg">
            {PRESETS.map(b => <button key={b} onClick={() => applyBudget(b)} className={`seg-item ${budget === b ? 'seg-active' : ''}`}>{b / 10000}万</button>)}
          </div>
          <input value={input} onChange={e => setInput(e.target.value.replace(/[^0-9]/g, ''))} onBlur={() => applyBudget(Number(input) || 100)}
            onKeyDown={e => { if (e.key === 'Enter') applyBudget(Number(input) || 100) }}
            className="w-28 rounded-lg ring-1 ring-slate-200 px-2 py-1 text-sm font-mono text-right" inputMode="numeric" />
          <span className="text-xs text-slate-400">円まで</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold text-slate-500">勝率の土台</span>
          <div className="seg">
            {[['blend', 'データ＋オッズ'], ['market', 'オッズのみ']].map(([v, l]) => (
              <button key={v} onClick={() => { setBasis(v); ls.set('basis3', v) }} className={`seg-item ${basis === v ? 'seg-active' : ''}`}>{l}</button>
            ))}
          </div>
          {res.basis === 'blend' && <span className="text-[10px] font-bold text-indigo-600">いまはデータ＋オッズで計算した買い目です（各馬の「勝率」も混ぜた値）</span>}
          <span className="text-[10px] text-slate-400">「データ＋オッズ」は、オッズに近5走の着差・格・先行力・上がり・騎手・休み明け・キャリア・斤量・枠などを足した学習モデルです（WIN5過去268回・1,340レースで重みを推定）。検証では、オッズだけとの差はほぼありませんでした。オッズには、こうした公開データがすでに織り込まれています。数値は推定です</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold text-slate-500">選び方</span>
          <div className="seg">
            {[['profit', '黒字で当たる確率を最大'], ['hit', '的中率を最大'], ['er', '期待回収100%以上']].map(([v, l]) => (
              <button key={v} onClick={() => { setObjective(v); ls.set('objective', v) }} className={`seg-item ${objective === v ? 'seg-active' : ''}`}>{l}</button>
            ))}
          </div>
          <span className="text-[10px] text-slate-400">{objective === 'er' ? '期待回収が100%を超える組み合わせの中で、的中率が一番高いものを選ぶ（勝率÷票の割合＝妙味の高い馬から入れる）' : '黒字＝当たっても配当が投資額を下回る組み合わせ（人気馬ばかり）を数えない'}</span>
        </div>
      </div>

      {/* 結果（確定後） */}
      {allDone && (
        <div className="card p-4 space-y-2">
          <div className="text-sm font-black text-slate-800">結果確定</div>
          <div className="flex flex-wrap gap-2 text-xs">
            {legs.map((l, i) => {
              const w = l.horses.find(h => String(h.no) === l.winner)
              return <span key={i} className="rounded-lg bg-slate-100 px-2 py-1"><b>{l.label.split(' ')[0]}</b> {l.winner}番{w ? `（${w.pop}人気 ${w.odds}倍）` : ''}</span>
            })}
          </div>
          <div className="text-xs text-slate-700">
            払戻金 <b className="text-base">{rs?.payout ? yen(rs.payout) : '発表待ち'}</b>
            {rs?.hit_votes != null && <>（的中 {rs.hit_votes.toLocaleString()}票）</>}
            {rs?.votes ? <>　発売 {rs.votes.toLocaleString()}票</> : null}
          </div>
          {rs?.remaining?.length ? <div className="text-[11px] text-slate-500">各レース後の残り票数：{rs.remaining.map(x => x.toLocaleString()).join(' → ')}</div> : null}
          {boughtToday && <div className={`text-xs font-bold ${dead ? 'text-rose-700' : 'text-emerald-700'}`}>あなたの買い目：{status.filter(s => s === 'hit').length}/5レース的中{dead ? '（不的中）' : '（的中！）'}</div>}
        </div>
      )}

      {/* サマリー */}
      {!allDone && <div className="card overflow-hidden">
        {decided > 0 && <div className="px-4 pt-3 text-[11px] text-amber-700">{decided}レース確定済み。確定したレースは勝ち馬1頭に固定し、残り{legs.length - decided}レースで計算しています（的中率は「確定分が当たっている前提」の値）</div>}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-4">
          <div className="stat"><div className="stat-label">点数・投資額</div><div className="stat-value">{pl.tickets.toLocaleString()}点</div><div className="text-[10px] text-slate-400">{yen(pl.stake)}（{pl.counts.join('×')}）</div></div>
          <div className="stat"><div className="stat-label">的中率（見立て）</div><div className="stat-value text-emerald-700">{(pl.hit_prob * 100).toFixed(1)}%</div><Bar value={pl.hit_prob} className="h-1 mt-1" color="from-emerald-400 to-emerald-600" /><div className="text-[10px] text-slate-400">約{Math.max(1, Math.round(1 / Math.max(pl.hit_prob, 1e-6)))}回に1回</div></div>
          <div className="stat"><div className="stat-label">当たったときの配当（目安）</div><div className="stat-value">{man(pl.payout_median)}</div><div className="text-[10px] text-slate-400">最低 {man(pl.payout_min)}〜</div></div>
          <div className="stat"><div className="stat-label">期待回収（見立てどおりなら）</div><div className={`stat-value ${pl.expected_return >= 1 ? 'text-emerald-700' : 'text-rose-600'}`}>{(pl.expected_return * 100).toFixed(0)}%</div><div className="text-[10px] text-slate-400">黒字で当たる確率 {(pl.profit_prob * 100).toFixed(1)}%</div></div>
        </div>
        {objective === 'er' && pl.er_target && (
          <div className={`mx-4 mb-3 rounded-lg px-3 py-2 text-[11px] leading-relaxed ${pl.er_target.feasible ? 'bg-emerald-50 text-emerald-900' : 'bg-rose-50 text-rose-900'}`}>
            {pl.er_target.feasible
              ? <>期待回収 <b>{(pl.expected_return * 100).toFixed(0)}%</b> を満たす中で的中率が最大の組み合わせです。100%を超えている理由は、あなたの<b>◎○の印</b>（オッズより勝ちやすいという見立て）です。印が外れていれば期待回収は下がります。</>
              : <><b>見送り推奨。</b>今の印では、どう組んでも期待回収は最大 {((pl.er_target.max_er ?? 0) * 100).toFixed(0)}% で、100%に届きません（WIN5は控除30%）。オッズより勝ちやすいと思う馬に<b>◎</b>を付けると、その見立てで100%を超える組み合わせを探します。</>}
          </div>
        )}
        {pl.expected_return < 1 && objective !== 'er' && (
          <p className="px-4 pb-3 text-[11px] text-slate-600 leading-relaxed">
            WIN5は控除が30%と大きく、キャリーオーバーがない日は期待回収が100%を超えにくい馬券です。ここでの期待回収は単勝オッズがそのまま正しいとした場合の値（WIN5の票が本命に集まる傾向・実際の払戻の出方は過去264回で補正済み）で、あなたの印（◎○×）がオッズより正確なほど上がります。
          </p>
        )}
        <div className="border-t border-slate-100 bg-slate-50/70 px-4 py-2 text-[11px] text-slate-600">
          上の数字は<b>おすすめの買い目</b>（{legs.map(l => (l.picked || []).length).join('×')}）の値です。おすすめは予算・オッズ・確定したレースに合わせて自動で変わります。買う馬は下の「自分の買い目」で決めてください。
        </div>
      </div>}

      {/* 自分の買い目（勝手に変わらない） */}
      <div className={`card overflow-hidden ring-2 ${boughtToday ? (dead ? 'ring-rose-300' : 'ring-emerald-300') : 'ring-brand-200'}`}>
        <div className="px-4 py-2.5 bg-brand-600 text-white flex items-center justify-between gap-2">
          <span className="text-sm font-black">自分の買い目{boughtToday ? '（購入済み・固定）' : myPicks ? '（編集中）' : ''}</span>
          <span className="text-[10px] text-white/70 text-right">{mineEff?.saved_at ? `${mineEff.saved_at}${mine ? ' 保存' : ''}` : ''}{synced && <span className="block">スマホ・PCで共有中（{synced} 確認）</span>}</span>
        </div>
        {!myPicks ? (
          <div className="p-4 space-y-2">
            <p className="text-xs text-slate-600 leading-relaxed">おすすめの買い目をもとに、自分の買い目を作ります。作ったあとは下の各レースの<b>「買う」の四角</b>をタップして馬を足したり外したりできます。保存した買い目は、オッズが動いてもレースが進んでも<b>勝手に変わりません</b>。</p>
            <button onClick={makeMine} className="text-sm font-bold rounded-lg px-4 py-2 bg-brand-600 text-white hover:bg-brand-700">おすすめをもとに自分の買い目を作る</button>
          </div>
        ) : (
          <div className="p-4 space-y-3">
            <div className="space-y-1">
              {legs.map((l, i) => {
                const st = status[i]
                return (
                  <div key={l.race_id} className="flex items-start gap-2 text-xs">
                    <span className="w-28 shrink-0 font-bold text-slate-700">{i + 1}. {l.label.split(' ')[0]}{l.post_time && <span className="font-normal text-slate-400 ml-1">{l.post_time}</span>}</span>
                    <span className="w-8 shrink-0 text-right font-mono text-slate-500">{myPicks[i].length}頭</span>
                    <span className="flex flex-wrap gap-1">
                      {myPicks[i].length === 0 && <span className="text-rose-600 font-bold">未選択（このままでは0点）</span>}
                      {myPicks[i].map(no => {
                        const h = l.horses.find(x => x.no === no)
                        const w = l.winner === String(no)
                        return <span key={no} className={`rounded px-1.5 py-0.5 font-mono ${w ? 'bg-gold-300 font-black' : 'bg-slate-100'}`} title={h?.name}>{no}<span className="font-sans text-[10px] text-slate-500 ml-0.5">{h?.name.slice(0, 5)}</span></span>
                      })}
                    </span>
                    {st === 'hit' && <span className="ml-auto text-emerald-700 font-black">○</span>}
                    {st === 'miss' && <span className="ml-auto text-rose-600 font-black">×</span>}
                  </div>
                )
              })}
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div className="stat"><div className="stat-label">最終の点数</div><div className="stat-value">{myTickets.toLocaleString()}点</div><div className="text-[10px] text-slate-400">{myPicks.map(p => p.length).join('×')}</div></div>
              <div className="stat"><div className="stat-label">金額（1点100円）</div><div className="stat-value">{yen(myTickets * 100)}</div><div className="text-[10px] text-slate-400">予算 {yen(budget)}{myTickets * 100 > budget ? '（超過）' : ''}</div></div>
              <div className="stat"><div className="stat-label">的中率（推定）</div><div className="stat-value text-emerald-700">{(myHit * 100).toFixed(1)}%</div><div className="text-[10px] text-slate-400">今の勝率で計算</div></div>
            </div>
            {myEval && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="text-[10px] text-slate-400"><tr><th className="text-left font-normal">勝率の出し方</th><th className="text-right font-normal">的中率</th><th className="text-right font-normal">回収率（期待値）</th><th className="text-right font-normal">黒字で当たる</th><th className="text-right font-normal">配当の目安</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {(['いまの設定（' + (res.basis === 'blend' ? 'データ＋オッズ' : 'オッズのみ') + '）', 'オッズのみ', 'データ込みモデル'] as const).map((lab, k) => (
                      <tr key={k} className={k === 0 ? 'font-bold' : ''}>
                        <td className="py-1">{lab}</td>
                        <td className="text-right font-mono text-emerald-700">{(myEval[k].hit * 100).toFixed(1)}%</td>
                        <td className={`text-right font-mono ${myEval[k].er >= 1 ? 'text-emerald-700' : 'text-rose-600'}`}>{(myEval[k].er * 100).toFixed(0)}%</td>
                        <td className="text-right font-mono">{(myEval[k].profit * 100).toFixed(1)}%</td>
                        <td className="text-right">{man(myEval[k].med)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-1 text-[10px] text-slate-500 leading-relaxed">回収率＝当たったときの配当×的中率÷投資額（推定）。100%を超えれば長く続けてプラスの見込み、下回ればマイナスの見込みです。配当はWIN5の票が単勝人気どおりに入る想定の概算です。</p>
              </div>
            )}
            <pre className="text-xs font-mono text-slate-800 whitespace-pre-wrap bg-slate-50 rounded-lg p-2">{ticketText}</pre>
            <div className="flex flex-wrap gap-2">
              <button onClick={copy} className="text-xs font-bold rounded-lg px-3 py-1.5 bg-white ring-1 ring-slate-200 hover:ring-brand-300">{copied ? 'コピーしました' : '買い目をコピー'}</button>
              {boughtToday
                ? <button onClick={() => saveMine({ ...mineEff!, bought: false, saved_at: nowStr() })} className="text-xs rounded-lg px-3 py-1.5 bg-white ring-1 ring-slate-200 text-slate-600">購入済みを取り消して編集する</button>
                : <>
                  <button onClick={() => saveMine({ ...mineEff!, bought: true, saved_at: nowStr() })} disabled={myTickets === 0} className="text-xs font-bold rounded-lg px-3 py-1.5 bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-40">この買い目で購入した（固定）</button>
                  <button onClick={() => { if (confirm('今のおすすめで作り直しますか？（いまの自分の買い目は消えます）')) makeMine() }} className="text-xs rounded-lg px-3 py-1.5 bg-white ring-1 ring-slate-200 text-slate-600">おすすめで作り直す</button>
                  <button onClick={() => { if (confirm('自分の買い目を消しますか？')) saveMine(null) }} className="text-xs rounded-lg px-3 py-1.5 text-slate-400 hover:underline">消す</button>
                </>}
            </div>
            {boughtToday && (
              <div className={`rounded-lg px-3 py-2 text-xs font-bold ${dead ? 'bg-rose-50 text-rose-800' : 'bg-emerald-50 text-emerald-800'}`}>
                購入済み {yen(boughtToday.stake)}：{status.map((s, i) => `${i + 1}${s === 'hit' ? '○' : s === 'miss' ? '×' : '…'}`).join(' ')}
                {dead ? '　残念、ここで不的中です' : status.every(s => s === 'hit') ? '　的中！' : status.some(s => s === 'hit') ? '　生き残り中' : ''}
              </div>
            )}
            {!boughtToday && <p className="text-[10px] text-slate-500">下の各レースで「買う」の四角をタップすると、この買い目に馬を足したり外したりできます。四角の下に「推奨」とある馬は、今のおすすめに入っている馬です。</p>}
          </div>
        )}
      </div>

      {/* 本命が飛ぶパターン */}
      {!allDone && res.fade && res.fade.length > 0 && (
        <div className="card p-4 space-y-3">
          <div className="text-sm font-black text-slate-800">1倍台の本命が飛ぶパターン</div>
          <p className="text-[11px] text-slate-500 leading-relaxed">
            過去のWIN5 264回（2023〜2026）の検証：WIN5の票は単勝より本命に集まり（1倍台の本命は単勝支持の約1.05倍）、本命の実際の勝率は単勝支持の0.97倍。
            そのため<b>1倍台の本命は、WIN5では10倍前後の馬より1割強「割高」</b>です。ただし本命を消すと的中率は約半分になり、過去の実際の回収は本命込みとほぼ同じでした（当たる回数が少なく、数回の高配当で結果が決まるため）。
          </p>
          <div className="space-y-1.5">
            {res.fade.map(f => (
              <div key={f.leg} className="rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <b>{legs[f.leg - 1].label.split(' ')[0]}</b>：{f.fav}番 {f.fav_odds}倍（勝率 {(f.fav_prob * 100).toFixed(0)}%）
                {f.covered ? <>
                  <div className="mt-1 grid grid-cols-2 gap-2">
                    <div>本命が勝つ：的中 <b>{f.if_win ? (f.if_win.hit_prob * 100).toFixed(1) : '0'}%</b>・配当 {f.if_win ? man(f.if_win.payout_median) : '-'}</div>
                    <div className={f.if_lose ? '' : 'text-rose-600'}>本命が飛ぶ：{f.if_lose ? <>的中 <b>{(f.if_lose.hit_prob * 100).toFixed(1)}%</b>・配当 {man(f.if_lose.payout_median)}（他{f.others}頭）</> : <b>この時点で不的中（1頭だけ）</b>}</div>
                  </div>
                </> : <span className="ml-1 text-amber-700">今の買い目では消しています（飛ぶ方に賭けた形）</span>}
              </div>
            ))}
          </div>
          {res.fade_alt && res.fade.some(f => f.covered) && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="text-slate-400 text-[10px]"><th className="text-left font-normal">買い方</th><th className="text-right font-normal">形</th><th className="text-right font-normal">的中率</th><th className="text-right font-normal">配当の目安</th><th className="text-right font-normal">期待回収</th><th /></tr></thead>
                <tbody>
                  <tr><td>今の買い目</td><td className="text-right font-mono">{pl.counts.join('×')}</td><td className="text-right font-mono text-emerald-700">{(pl.hit_prob * 100).toFixed(1)}%</td><td className="text-right">{man(pl.payout_median)}</td><td className="text-right font-mono">{(pl.expected_return * 100).toFixed(0)}%</td><td /></tr>
                  {res.fade_hedge && !hedge && <tr><td>本命＋もう1頭（保険）</td><td className="text-right font-mono">{res.fade_hedge.counts.join('×')}</td><td className="text-right font-mono text-emerald-700">{(res.fade_hedge.hit_prob * 100).toFixed(1)}%</td><td className="text-right">{man(res.fade_hedge.payout_median)}</td><td className="text-right font-mono">{(res.fade_hedge.expected_return * 100).toFixed(0)}%</td>
                    <td className="text-right"><button className="text-[11px] font-bold text-brand-700 hover:underline" onClick={() => { setHedge(true); ls.set('hedge', true) }}>この案にする</button></td></tr>}
                  {hedge && <tr><td colSpan={6} className="text-[11px] text-amber-700">今は「本命＋もう1頭（保険）」で組んでいます。<button className="font-bold underline" onClick={() => { setHedge(false); ls.set('hedge', false) }}>保険をやめる</button></td></tr>}
                  <tr><td>1倍台の本命を消す</td><td className="text-right font-mono">{res.fade_alt.counts.join('×')}</td><td className="text-right font-mono text-emerald-700">{(res.fade_alt.hit_prob * 100).toFixed(1)}%</td><td className="text-right">{man(res.fade_alt.payout_median)}</td><td className="text-right font-mono">{(res.fade_alt.expected_return * 100).toFixed(0)}%</td>
                    <td className="text-right"><button className="text-[11px] font-bold text-brand-700 hover:underline" onClick={() => setMarks(m => { const n = { ...m }; res.fade!.forEach(f => { if (n[`${f.leg}-${f.fav}`] !== 'A') n[`${f.leg}-${f.fav}`] = 'X' }); ls.set(`marks-${day}`, n); return n })}>この案にする</button></td></tr>
                </tbody>
              </table>
              <p className="mt-1 text-[10px] text-slate-400">「この案にする」で本命に×が付きます。馬をタップして印を外せば元に戻ります。</p>
            </div>
          )}
        </div>
      )}

      {/* 各レース */}
      <div className="grid gap-3 lg:grid-cols-2">
        {legs.map((l, i) => {
          const picked = new Set(myPicks?.[i] || l.picked || [])
          const rec = new Set(l.picked || [])
          return (
            <div key={l.race_id} className="card overflow-hidden">
              <div className="flex items-center justify-between gap-2 px-4 py-2.5 bg-ink-950 text-white">
                <div className="min-w-0">
                  <span className="text-[10px] font-black text-gold-400 mr-2">{i + 1}レース目</span>
                  <span className="text-sm font-bold">{l.label}</span>
                  <span className="text-[10px] text-white/50 ml-2 font-mono">{l.post_time}発走</span>
                  {l.track && <span className="text-[10px] text-white/70 ml-2">{l.weather ? `${l.weather}・` : ''}馬場 {l.track}</span>}
                </div>
                <div className="text-right shrink-0">
                  {l.winner ? <span className="text-xs font-black text-gold-300">1着 {l.winner}番</span>
                    : <span className="text-xs font-bold">{myPicks ? '自分' : 'おすすめ'} {picked.size}頭 <span className="text-white/60 font-normal">（{(l.horses.filter(h => picked.has(h.no)).reduce((t, h) => t + h.prob, 0) * 100).toFixed(0)}%）</span></span>}
                </div>
              </div>
              <RaceSummary l={l} />
              {l.pace && <PaceNote text={l.pace} />}
              <div className="flex items-center gap-2 px-3 py-1 text-[9px] text-slate-400 bg-slate-50 border-b border-slate-100">
                <span className="w-7 text-center">買う</span><span className="w-4 text-center">印</span><span className="w-5 text-right">番</span>
                <span className="flex-1">馬名・騎手／近3走<button onClick={() => setMemoOpen(!memoOpen)} className="ml-2 text-brand-700 font-semibold">{memoOpen ? 'メモ・近走を短く' : 'メモ・近走を全部表示'}</button></span>
                <span className="hidden sm:inline w-10 text-right" title="勝率÷WIN5の票の割合。1以上なら割安">妙味</span>
                <span className="w-11 text-right">単勝</span>
                <span className="w-14 text-right">勝率</span>
              </div>
              <div className="divide-y divide-slate-100">
                {l.horses.map(h => {
                  const mk = marks[`${i + 1}-${h.no}`] || ''
                  const on = picked.has(h.no)
                  const win = l.winner === String(h.no)
                  return (
                    <div key={h.no} role="button" onClick={() => cycle(i + 1, h.no)}
                      className={`w-full text-left px-2 sm:px-3 py-1.5 flex items-start gap-1.5 sm:gap-2 text-xs transition cursor-pointer ${win ? 'bg-gold-100' : on ? 'bg-brand-50' : 'hover:bg-slate-50'} ${mk === 'X' ? 'opacity-50' : ''}`}>
                      <button onClick={e => { e.stopPropagation(); toggleMine(i, h.no) }} disabled={!!boughtToday}
                        className="w-7 shrink-0 flex flex-col items-center pt-0.5" title="自分の買い目に入れる／外す">
                        <span className={`w-5 h-5 rounded-md flex items-center justify-center font-black text-[12px] ${on ? 'bg-brand-600 text-white' : 'ring-1 ring-slate-300 bg-white text-transparent'}`}>✓</span>
                        {myPicks && rec.has(h.no) && <span className="text-[8px] text-sky-600 font-bold leading-tight mt-0.5 whitespace-nowrap">推奨</span>}
                      </button>
                      <span className={`w-4 shrink-0 text-center font-black pt-0.5 ${mk === 'A' ? 'text-rose-600' : mk === 'B' ? 'text-sky-600' : 'text-slate-500'}`}>{MARK_LABEL[mk] || ''}</span>
                      <span className="w-5 shrink-0 text-right font-mono font-bold text-slate-800 pt-0.5">{h.no}</span>
                      <span className="flex-1 min-w-0 font-bold text-slate-800"><span className="block truncate">{h.name}</span>
                        <span className="block font-normal text-[11px] text-slate-700">騎手 <b>{h.jockey || '未定'}</b>{h.weight ? <span className="text-slate-500">・馬体重 {h.weight}</span> : null}</span>
                        <span className="block font-normal text-[10px] text-slate-500 truncate">{h.recent ? h.recent.split(' ').join('・') : '初出走'}</span>
                        <ProfileChips p={h.profile} cond={l.cond} />
                        {h.notes?.length ? <span className="flex flex-wrap gap-1 mt-0.5">{h.notes.map((n, k) => <span key={k} className="font-normal text-[9px] bg-slate-100 text-slate-600 rounded px-1">{n}</span>)}</span> : null}
                        {h.expert && (h.expert.expert || h.expert.training || h.expert.note) && (
                          <span className="block mt-1 font-normal text-[10px] text-slate-600 whitespace-normal leading-relaxed space-y-0.5">
                            {([['予想', h.expert.expert], ['調教', h.expert.training], ['メモ', h.expert.note]] as const).filter(([, t]) => t).map(([k, t]) => (
                              <span key={k} className="block" style={memoOpen ? undefined : { display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}><b className="text-violet-700 mr-1">{k}</b>{t}</span>
                            ))}
                          </span>
                        )}
                        {h.past && h.past.length > 0 && (
                          <span className="block mt-0.5">
                            <button onClick={e => { e.stopPropagation(); setPastOpen(o => ({ ...o, [`${i}-${h.no}`]: !o[`${i}-${h.no}`] })) }} className="font-semibold text-[10px] text-brand-700">{pastOpen[`${i}-${h.no}`] || memoOpen ? '近走を閉じる' : `近${h.past.length}走の詳細`}</button>
                            {(pastOpen[`${i}-${h.no}`] || memoOpen) && (
                              <span className="block mt-0.5 font-normal text-[10px] text-slate-600 leading-relaxed">
                                {h.past.map((p, k) => (
                                  <span key={k} className="block whitespace-normal">
                                    <span className="text-slate-400">{p.date.slice(2).replaceAll('-', '/')}</span> {p.venue} {p.class_name} {p.surface}{p.distance}m：
                                    <b className={p.rank === 1 ? 'text-rose-600' : p.rank != null && p.rank <= 3 ? 'text-slate-800' : 'text-slate-500'}>{p.rank != null ? `${p.rank}着` : '中止・除外'}</b>
                                    {p.field ? `（${p.field}頭${p.pop != null ? `・${p.pop}番人気` : ''}）` : p.pop != null ? `（${p.pop}番人気）` : ''}
                                    {p.passing && p.passing.length > 0 && `・通過${p.passing.join('-')}`}
                                    {p.margin != null && (p.margin <= 0 ? `・2着に${Math.abs(p.margin).toFixed(1)}秒差` : `・勝ち馬から${p.margin.toFixed(1)}秒差`)}
                                    {p.last3f != null && `・上がり${p.last3f}秒`}
                                    {p.jockey && <span className="text-slate-400">・{p.jockey}</span>}
                                  </span>
                                ))}
                              </span>
                            )}
                          </span>
                        )}</span>
                      <span className={`hidden sm:inline w-10 text-right font-mono text-[10px] ${h.value >= 1 ? 'text-emerald-700 font-bold' : 'text-slate-400'}`} title="妙味＝勝率÷WIN5の票の割合（1以上なら割安）">{h.value.toFixed(2)}</span>
                      <span className="w-11 shrink-0 text-right font-mono leading-tight"><span className="block text-slate-700">{h.odds.toFixed(1)}倍</span><span className="block text-[9px] text-slate-400">{h.pop}番人気</span></span>
                      <span className="w-14 shrink-0 text-right font-mono text-[10px] leading-tight">
                        <span className="block text-slate-800 font-bold text-xs">{(h.prob * 100).toFixed(0)}%</span>
                        <span className="block text-slate-400 whitespace-nowrap">オッズ{(h.market_prob * 100).toFixed(0)}%</span>
                        <span className="block text-slate-400 whitespace-nowrap"><span className={h.data_prob != null && h.data_prob > h.market_prob * 1.3 ? 'text-emerald-700 font-bold' : h.data_prob != null && h.data_prob < h.market_prob * 0.7 ? 'text-rose-600 font-bold' : ''}>データ込み{h.data_prob != null ? `${(h.data_prob * 100).toFixed(0)}%` : '-'}</span></span>
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
      <p className="text-[10px] text-slate-500 leading-relaxed px-1">
        左の四角で自分の買い目に入れる／外す。馬の行をタップで 印なし → <b className="text-rose-600">◎</b>（必ず入れる・勝率×1.5）→ <b className="text-sky-600">○</b>（勝率×1.2）→ <b>×</b>（買わない）。勝率は単勝オッズの支持率をそのまま使っています（WIN5対象の上級条件1,340レースで確かめると、補正の必要はほぼありませんでした）。緑の数字は妙味（勝率÷WIN5の票の割合）で、1以上が割安です。右端は最終勝率と、その下に「オッズだけの勝率・データ込みモデルの勝率」（モデルがオッズより3割以上高いと緑、低いと赤）。モデルは過去1,340レースで学習しましたが、オッズだけとの差はわずかです。調教・展開・予想家の評価は入っていません。配当の目安は売上{man(res.assumed_sales)}・票が単勝人気どおりに入る想定の概算です。
      </p>

      {/* 予算ごとの比較 */}
      <div className="card overflow-hidden">
        <div className="px-4 py-2.5 text-[11px] font-black text-slate-700 border-b border-slate-100">予算ごとの比較（今の印・選び方で）</div>
        <table className="w-full text-xs">
          <thead className="text-[10px] text-slate-400"><tr><th className="text-left px-4 py-1.5">予算</th><th className="text-right">点数</th><th className="text-right">頭数</th><th className="text-right">的中率</th><th className="text-right">期待回収</th><th className="text-right pr-4">配当の目安</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {res.curve.map(c => (
              <tr key={c.budget} onClick={() => applyBudget(c.budget)} className={`cursor-pointer hover:bg-slate-50 ${c.budget === budget ? 'bg-brand-50 font-bold' : ''}`}>
                <td className="px-4 py-1.5">{c.budget / 10000}万</td>
                <td className="text-right font-mono">{c.tickets}点</td>
                <td className="text-right font-mono">{c.counts.join('-')}</td>
                <td className="text-right font-mono text-emerald-700">{(c.hit_prob * 100).toFixed(1)}%</td>
                <td className={`text-right font-mono ${c.expected_return >= 1 ? 'text-emerald-700' : 'text-rose-600'}`}>{c.er_target && !c.er_target.feasible ? '見送り' : `${(c.expected_return * 100).toFixed(0)}%`}</td>
                <td className="text-right font-mono pr-4">{man(c.payout_median)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
