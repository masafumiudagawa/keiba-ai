import { useEffect, useMemo, useState } from 'react'
import { Bar } from '../ui'

interface Line { type: string; sel: number[]; amount: number; base_amount?: number; ref_odds?: number | null; odds: number; odds_is_real: boolean; hit_prob: number; payout: number; ev: number; group: string; note: string }
interface Scenario { order: number[]; prob: number; return: number; profit: number }
interface Plan {
  available: boolean; budget: number; total: number; lines: Line[]; hit_prob: number; expected_return: number
  anchor: number; anchor_out_prob: number; scenarios: Scenario[]; names: Record<string, string>
  expected_return_real?: number; bias_info?: { races: number; note: string }
  calibration?: { used: boolean; w_ai: number; races: number; note: string }
  odds_fetched_at?: string; combo_odds_fetched_at?: string; adaptive?: boolean; ref_odds_at?: string; all_types?: string[]; excluded?: string[];
  solidity?: { score: number; label: string; reasons: { points: number; text: string }[]; recommended_mode: string; recommended_ana: number }
  mode?: string; mode_requested?: string; ana_cap?: number;
  my_bets?: { bought_at: string; note?: string; result?: { order: number[]; text: string }; lines: { type: string; form: string; legs: number[][]; points: number; amount: number; payout: number; hit?: string }[]; stake: number; payout: number; app_plan_check?: string }
  er_guard?: { target: number; before: number; after: number; adjusted: boolean; feasible: boolean; stake: number; kept: number } | null; policy?: string; groups?: Record<string, string>; win_probs: Record<string, number>
}

const PRESETS = [10000, 30000, 50000, 100000]
const TYPE_ORDER = ['単勝', '複勝', '馬連', 'ワイド', '馬単', '3連複', '3連単']
const GROUP_STYLE: Record<string, string> = {
  A: 'ring-brand-200 bg-brand-50 text-brand-900', B: 'ring-emerald-200 bg-emerald-50 text-emerald-900', C: 'ring-amber-200 bg-amber-50 text-amber-900',
}
const GROUP_TAG: Record<string, string> = { A: 'bg-brand-600 text-white', B: 'bg-emerald-600 text-white', C: 'bg-amber-500 text-white' }
const yen = (n: number) => `¥${Math.round(n).toLocaleString()}`

export default function BetPlan({ raceId }: { raceId: string }) {
  const [budget, setBudget] = useState<number>(100000)
  const [input, setInput] = useState('100000')
  const [plan, setPlan] = useState<Plan | null>(null)
  const [loading, setLoading] = useState(true)

  const [tick, setTick] = useState(0)
  const [excluded, setExcluded] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem(`betplan-exclude-${raceId}`) || '[]') } catch { return [] }
  })
  const [allTypes, setAllTypes] = useState<string[]>([])
  const [paddock, setPaddock] = useState<Record<string, string>>(() => {
    try { return JSON.parse(localStorage.getItem(`betplan-paddock-${raceId}`) || '{}') } catch { return {} }
  })
  const cyclePaddock = (no: string) => setPaddock(pd => {
    const cur = pd[no] || ''
    const nextV = cur === '' ? 'A' : cur === 'A' ? 'C' : ''
    const next = { ...pd }; if (nextV) next[no] = nextV; else delete next[no]
    try { localStorage.setItem(`betplan-paddock-${raceId}`, JSON.stringify(next)) } catch { /* noop */ }
    return next
  })
  const load = <T,>(k: string, d: T): T => { try { const v = localStorage.getItem(`betplan-${k}-${raceId}`); return v ? JSON.parse(v) : d } catch { return d } }
  const save = (k: string, v: unknown) => { try { localStorage.setItem(`betplan-${k}-${raceId}`, JSON.stringify(v)) } catch { /* noop */ } }
  const [mode, setMode] = useState<string>(() => load('mode', 'auto'))
  const [ana, setAna] = useState<number | null>(() => load('ana', null))
  const [minEr, setMinEr] = useState<number>(() => load('miner', 1.05))
  const paddockParam = Object.entries(paddock).map(([k, v]) => `${k}:${v}`).join(',')
  useEffect(() => { if (plan?.all_types?.length) setAllTypes(plan.all_types) }, [plan])
  const toggleType = (t: string) => setExcluded(ex => {
    const next = ex.includes(t) ? ex.filter(x => x !== t) : [...ex, t]
    if (allTypes.length && next.length >= allTypes.length) return ex  // 全部は外せない
    try { localStorage.setItem(`betplan-exclude-${raceId}`, JSON.stringify(next)) } catch { /* noop */ }
    return next
  })
  // 最新オッズで配分を組み直すため 5分ごとに取り直す
  useEffect(() => {
    const iv = setInterval(() => setTick(x => x + 1), 5 * 60 * 1000)
    return () => clearInterval(iv)
  }, [])

  useEffect(() => {
    const t = setTimeout(() => {
      setLoading(true)
      fetch(`/api/races/${raceId}/betplan?budget=${budget}&exclude=${encodeURIComponent(excluded.join(','))}&paddock=${encodeURIComponent(paddockParam)}&mode=${mode}${ana !== null ? `&ana=${ana}` : ''}&min_er=${minEr}`, { cache: 'no-store' }).then(r => r.json()).then(setPlan).catch(() => setPlan(null)).finally(() => setLoading(false))
    }, tick ? 0 : 200)
    return () => clearTimeout(t)
  }, [raceId, budget, tick, excluded, paddockParam, mode, ana, minEr])

  const grouped = useMemo(() => {
    if (!plan?.lines) return []
    const m: Record<string, Line[]> = {}
    plan.lines.forEach(l => { (m[l.type] ||= []).push(l) })
    return TYPE_ORDER.filter(t => m[t]).map(t => ({ type: t, lines: m[t], sum: m[t].reduce((s, l) => s + l.amount, 0) }))
  }, [plan])

  if (!plan && !loading) return null
  if (plan && !plan.available) return null

  const nm = (n: number) => plan?.names?.[String(n)] || String(n)
  const roi = plan ? plan.expected_return / Math.max(plan.total, 1) : 0

  const mb = plan?.my_bets
  return (
    <>
    {mb && (
      <div className="card overflow-hidden mb-4 ring-2 ring-brand-200">
        <div className="px-4 py-2.5 bg-brand-600 text-white flex items-center justify-between">
          <span className="text-sm font-black">自分の購入（記録）</span>
          <span className="text-[10px] text-white/70">{mb.bought_at} {mb.note}</span>
        </div>
        <div className="p-4 space-y-2 text-xs">
          {mb.result && <div className="text-slate-700">結果：<b>{mb.result.text}</b></div>}
          {mb.lines.map((l, i) => (
            <div key={i} className={`rounded-lg px-3 py-2 ring-1 ${l.payout > 0 ? 'ring-emerald-300 bg-emerald-50' : 'ring-slate-200'}`}>
              <div className="flex justify-between gap-2"><b>{l.type} {l.form}{l.points}点</b><span className="font-mono">{yen(l.amount)} → <b className={l.payout > 0 ? 'text-emerald-700' : 'text-slate-400'}>{yen(l.payout)}</b></span></div>
              <div className="text-slate-600 font-mono mt-0.5">{l.legs.map(g => g.join(',')).join(' → ')}{l.hit && <span className="ml-2 text-emerald-700 font-sans font-bold">的中 {l.hit}</span>}</div>
            </div>
          ))}
          <div className="flex justify-between font-bold text-sm pt-1"><span>合計 {yen(mb.stake)} → {yen(mb.payout)}</span><span className={mb.payout >= mb.stake ? 'text-emerald-700' : 'text-rose-600'}>{mb.payout >= mb.stake ? '+' : ''}{yen(mb.payout - mb.stake)}（回収{Math.round(mb.payout / Math.max(mb.stake, 1) * 100)}%）</span></div>
          {mb.app_plan_check && <p className="text-[11px] text-slate-500 leading-relaxed">{mb.app_plan_check}</p>}
        </div>
      </div>
    )}
    <div className="card overflow-hidden">
      {/* ヘッダー */}
      <div className="px-4 sm:px-5 pt-4 sm:pt-5 pb-3 flex flex-wrap items-end justify-between gap-3 border-b border-slate-100">
        <div>
          <div className="eyebrow">BETTING PLAN</div>
          <h3 className="text-lg font-extrabold tracking-tight text-slate-900">資金配分プラン</h3>
          <p className="text-[11px] text-slate-500 mt-0.5">総合レビューの勝率見立て × 最新オッズで、券種ごとに金額を配分（予算を変えると比例して再計算）</p>
          <p className="text-[11px] text-amber-800 bg-amber-50 rounded px-2 py-1 mt-1 leading-relaxed">過去の検証（2023〜2026年のG1 91レースに同じ形の配分を当てはめた場合）：回収率は約88〜95%（95%の範囲 72〜113%）で、続けて買うとマイナスの見込みです。AIの結論どおりの実績はジャパンC 46%・チャンピオンズC 84%。期待値は推定で、プラスは保証できません。</p>
          {plan?.bias_info?.races ? <p className="text-[11px] text-slate-700 bg-slate-100 rounded px-2 py-1 mt-1 leading-relaxed">実際の払戻データ（JRA {plan.bias_info.races.toLocaleString()}レース）で見ると、人気薄の馬や組合せほど回収率が低く（3連複の人気薄は約43%、3連単の人気薄は約50%）、人気どころの組合せほど高い（3連複の上位は約88%、複勝1倍台は約90〜96%）。「実際の払戻データで補正」の値はこの偏りを入れた期待回収です。100%を超える券種・帯は見つかっていません。</p> : null}
          {plan?.calibration?.used && <p className="text-[11px] text-indigo-800 bg-indigo-50 rounded px-2 py-1 mt-1 leading-relaxed">見立ての補正：結果の出たG1では、AIの見立てよりオッズの方が勝ち馬を高く見ていました。そのため勝率は「オッズ {Math.round((1 - plan!.calibration!.w_ai) * 100)}%・AIの見立て {Math.round(plan!.calibration!.w_ai * 100)}%」で混ぜて使っています（G1 {plan!.calibration!.races}レースの実績から。レースが終わるたびに自動で見直します）。</p>}
          {plan?.adaptive && (
            <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 ring-1 ring-inset ring-emerald-200 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
              <span className="relative flex h-1.5 w-1.5"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" /><span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-500" /></span>
              最新オッズで自動調整中{plan.odds_fetched_at ? `（${plan.odds_fetched_at.slice(11, 16)} 時点）` : ''}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="seg">
            {PRESETS.map(v => (
              <button key={v} onClick={() => { setBudget(v); setInput(String(v)) }} className={`seg-item ${budget === v ? 'seg-active' : ''}`}>{v >= 10000 ? `${v / 10000}万` : v.toLocaleString()}</button>
            ))}
          </div>
          <div className="flex items-center gap-1">
            <span className="text-xs text-slate-400">¥</span>
            <input value={input} inputMode="numeric" onChange={e => setInput(e.target.value.replace(/[^0-9]/g, ''))}
              onBlur={() => { const v = Math.max(1000, Number(input) || 100000); setBudget(v); setInput(String(v)) }}
              onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }}
              className="input !w-28 !py-1.5 text-right" />
          </div>
        </div>
      </div>

      {!plan ? <div className="p-6 text-sm text-slate-400">計算中…</div> : (
        <div className={`transition-opacity ${loading ? 'opacity-50' : ''}`}>
          {/* 堅さ判定と買い方 */}
          {plan.solidity && (() => {
            const sd = plan.solidity
            const tone = sd.label === '堅い' ? 'from-emerald-500 to-emerald-600' : sd.label === '荒れ気味' ? 'from-rose-500 to-orange-500' : 'from-sky-500 to-brand-600'
            const anaPct = Math.round((plan.ana_cap ?? 0) * 100)
            return (
              <div className="mx-4 sm:mx-5 mt-4 rounded-xl ring-1 ring-inset ring-slate-200 overflow-hidden">
                <div className="grid sm:grid-cols-[13rem_1fr]">
                  <div className={`bg-gradient-to-br ${tone} text-white p-3.5`}>
                    <div className="text-[10px] font-bold tracking-widest opacity-80">AIの堅さ判定</div>
                    <div className="flex items-baseline gap-2 mt-0.5">
                      <span className="text-3xl font-black">{sd.label}</span>
                      <span className="font-mono text-sm font-bold opacity-90">{sd.score}<span className="text-[10px] opacity-70">/100</span></span>
                    </div>
                    <div className="h-1.5 rounded-full bg-white/25 mt-2 overflow-hidden"><div className="h-full bg-white rounded-full" style={{ width: `${sd.score}%` }} /></div>
                    <div className="text-[10px] mt-2 opacity-90">おすすめ: {sd.recommended_mode === 'solid' ? '堅め（上位3頭軸）' : '標準（期待値重視）'}・穴 {Math.round(sd.recommended_ana * 100)}%</div>
                  </div>
                  <div className="p-3.5 bg-white">
                    <ul className="text-[11px] text-slate-600 space-y-0.5">
                      {sd.reasons.slice(0, 5).map((r, i) => (
                        <li key={i} className="flex gap-1.5"><span className={`font-mono font-bold w-8 shrink-0 text-right ${r.points > 0 ? 'text-emerald-600' : 'text-rose-500'}`}>{r.points > 0 ? '+' : ''}{r.points}</span>{r.text}</li>
                      ))}
                    </ul>
                  </div>
                </div>
                <div className="border-t border-slate-100 bg-slate-50/70 p-3 flex flex-wrap items-center gap-x-5 gap-y-2.5">
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-bold text-slate-500">買い方</span>
                    <div className="seg">
                      {[['auto', 'AIにおまかせ'], ['solid', '堅め'], ['standard', '標準']].map(([k, l]) => (
                        <button key={k} onClick={() => { setMode(k); save('mode', k) }} className={`seg-item ${mode === k ? 'seg-active' : ''}`}>{l}</button>
                      ))}
                    </div>
                    {mode === 'auto' && <span className="text-[10px] text-slate-400">→ {plan.mode === 'solid' ? '堅め' : '標準'}</span>}
                  </div>
                  <div className="flex items-center gap-2 flex-1 min-w-[14rem]">
                    <span className="text-[11px] font-bold text-slate-500 whitespace-nowrap">穴の上限</span>
                    <input type="range" min={0} max={30} step={5} value={anaPct}
                      onChange={e => { const v = Number(e.target.value) / 100; setAna(v); save('ana', v) }} className="flex-1 accent-amber-500" />
                    <span className="font-mono text-xs font-bold text-amber-700 w-9 text-right">{anaPct}%</span>
                    {ana !== null && <button onClick={() => { setAna(null); save('ana', null) }} className="text-[10px] text-brand-600 font-bold hover:underline whitespace-nowrap">AI推奨に戻す</button>}
                  </div>
                </div>
                <div className="border-t border-slate-100 bg-slate-50/70 px-3 py-2.5 flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-bold text-slate-500">期待回収の下限</span>
                  <div className="seg">
                    {[[1.05, '105%'], [1.0, '100%'], [0, 'なし']].map(([v, l]) => (
                      <button key={String(v)} onClick={() => { setMinEr(Number(v)); save('miner', Number(v)) }} className={`seg-item ${minEr === v ? 'seg-active' : ''}`}>{l}</button>
                    ))}
                  </div>
                  <span className="text-[10px] text-slate-400">期待値1未満の買い目を減らし、1以上の買い目を増やして下限を守ります</span>
                </div>
                {plan.er_guard?.adjusted && (
                  <div className={`px-3 py-2.5 text-[11px] leading-relaxed border-t ${plan.er_guard.feasible ? 'bg-amber-50 border-amber-100 text-amber-900' : 'bg-rose-50 border-rose-100 text-rose-900'}`}>
                    {!plan.er_guard.feasible || plan.er_guard.stake === 0
                      ? <><b>見送り推奨。</b>この買い方では期待値1を超える買い目がほとんどなく、期待回収{Math.round(plan.er_guard.target * 100)}%を満たせません。穴の上限を上げるか、「標準」に切り替えてください。</>
                      : <>そのままだと期待回収{Math.round(plan.er_guard.before * 100)}%のため、期待値の低い買い目を減らして<b>{Math.round(plan.er_guard.after * 100)}%</b>に調整しました。{plan.er_guard.kept > 0 && <> 下限を守れる金額は<b>{yen(plan.er_guard.stake)}</b>までなので、残り<b>{yen(plan.er_guard.kept)}</b>は買わない（見送り）計算です。</>}</>}
                  </div>
                )}
              </div>
            )
          })()}

          {/* サマリー */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-4 sm:p-5">
            <div className="stat"><div className="stat-label">投資額</div><div className="stat-value">{yen(plan.total)}</div><div className="text-[10px] text-slate-400">{plan.lines.length}点</div></div>
            <div className="stat"><div className="stat-label">何かしら的中する確率</div><div className="stat-value text-emerald-700">{(plan.hit_prob * 100).toFixed(0)}%</div><Bar value={plan.hit_prob} className="h-1 mt-1" color="from-emerald-400 to-emerald-600" /></div>
            <div className="stat"><div className="stat-label">期待回収（見立てどおりなら）</div><div className={`stat-value ${roi >= 1 ? 'text-emerald-700' : 'text-rose-600'}`}>{yen(plan.expected_return)}</div><div className="text-[10px] text-slate-400">回収率 {(roi * 100).toFixed(0)}%</div>{plan.expected_return_real != null && <div className={`text-[10px] font-bold ${plan.expected_return_real >= plan.total ? 'text-emerald-700' : 'text-rose-600'}`}>実際の払戻データで補正：{Math.round(plan.expected_return_real / Math.max(plan.total, 1) * 100)}%</div>}</div>
            <div className="stat"><div className="stat-label">本命 {plan.anchor}番が3着外の確率</div><div className="stat-value text-rose-600">{(plan.anchor_out_prob * 100).toFixed(0)}%</div><div className="text-[10px] text-slate-400">{plan.groups?.B ? "この場合は保険（B）頼み" : "この場合ほぼ全額を失う"}</div></div>
          </div>

          {/* パドック評価 */}
          <div className="mx-4 sm:mx-5 mb-3 rounded-xl ring-1 ring-inset ring-violet-200 bg-violet-50/60 p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-1">
              <span className="text-[11px] font-black text-violet-900">パドック評価 <span className="font-normal text-violet-700">（タップで 普通 → <b>◎良い</b> → <b>×悪い</b>）</span></span>
              {paddockParam && <button onClick={() => { setPaddock({}); try { localStorage.removeItem(`betplan-paddock-${raceId}`) } catch { /* noop */ } }} className="text-[11px] text-violet-700 font-bold hover:underline">リセット</button>}
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {Object.entries(plan.win_probs).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([no]) => {
                const v = paddock[no]
                return (
                  <button key={no} onClick={() => cyclePaddock(no)}
                    className={`text-[11px] font-bold rounded-lg px-2 py-1 ring-1 ring-inset transition ${v === 'A' ? 'bg-emerald-600 text-white ring-emerald-600' : v === 'C' ? 'bg-rose-500 text-white ring-rose-500' : 'bg-white text-slate-700 ring-slate-200 hover:ring-violet-300'}`}>
                    {v === 'A' ? '◎' : v === 'C' ? '×' : ''}{no} {nm(Number(no))}
                  </button>
                )
              })}
            </div>
            <p className="text-[10px] text-violet-800/70 mt-1.5">◎は勝率×1.2、×は勝率×0.8 にして、的中率・期待値・金額をすぐ再計算します（この画面の買い目にだけ反映）。</p>
          </div>

          {/* 券種の選択 */}
          {allTypes.length > 1 && (
            <div className="px-4 sm:px-5 pb-3 flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-bold text-slate-500 mr-1">買う券種</span>
              {TYPE_ORDER.filter(t => allTypes.includes(t)).map(t => {
                const on = !excluded.includes(t)
                return (
                  <button key={t} onClick={() => toggleType(t)} aria-pressed={on}
                    className={`text-xs font-bold rounded-full px-3 py-1 ring-1 ring-inset transition ${on ? 'bg-brand-600 text-white ring-brand-600 hover:bg-brand-700' : 'bg-white text-slate-400 ring-slate-200 line-through hover:text-slate-600'}`}>
                    {on ? '✓ ' : ''}{t}
                  </button>
                )
              })}
              {excluded.length > 0 && (
                <>
                  <button onClick={() => { setExcluded([]); try { localStorage.removeItem(`betplan-exclude-${raceId}`) } catch { /* noop */ } }} className="text-[11px] text-brand-600 font-bold ml-1 hover:underline">すべて戻す</button>
                  <span className="basis-full text-[10px] text-slate-500 mt-0.5">外した券種の金額は、同じ戦略（A本線・B保険・C穴）の残りの買い目に振り分けています。</span>
                </>
              )}
            </div>
          )}

          {plan.policy && <p className="px-4 sm:px-5 -mt-1 mb-3 text-xs text-slate-600 leading-relaxed">{plan.policy}</p>}

          {/* 戦略別の配分 */}
          {plan.groups && Object.keys(plan.groups).length > 0 && (
            <div className="px-4 sm:px-5 pb-4 grid sm:grid-cols-3 gap-2">
              {Object.entries(plan.groups).map(([k, label]) => {
                const sum = plan.lines.filter(l => l.group === k).reduce((a, l) => a + l.amount, 0)
                return (
                  <div key={k} className={`rounded-xl p-3 ring-1 ring-inset ${GROUP_STYLE[k] || 'ring-slate-200 bg-slate-50'}`}>
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-black">{k}</span>
                      <span className="text-sm font-black font-mono">{yen(sum)}<span className="text-[10px] font-normal opacity-60 ml-1">{((sum / plan.total) * 100).toFixed(0)}%</span></span>
                    </div>
                    <div className="text-[11px] mt-1 leading-snug opacity-80">{label}</div>
                  </div>
                )
              })}
            </div>
          )}

          {/* 買い目 */}
          <div className="px-4 sm:px-5 pb-4 space-y-3">
            <div className="hidden sm:grid grid-cols-[minmax(0,1fr)_6rem_5rem_5rem_6.5rem] gap-x-3 px-3 text-[10px] text-slate-400 text-right">
              <span /><span>金額</span><span>オッズ</span><span>的中率</span><span>的中時払戻 / 期待値</span>
            </div>
            {grouped.map(g => (
              <div key={g.type} className="rounded-xl ring-1 ring-inset ring-slate-200 overflow-hidden">
                <div className="flex items-center justify-between bg-slate-50 px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-extrabold text-slate-900">{g.type}</span>
                    <span className="text-[10px] text-slate-400">{g.lines.length}点</span>
                    
                  </div>
                  <span className="text-xs font-bold font-mono text-slate-700">{yen(g.sum)}<span className="text-slate-400 font-normal ml-1">({((g.sum / plan.total) * 100).toFixed(0)}%)</span></span>
                </div>
                <div className="divide-y divide-slate-100">
                  {g.lines.map((l, i) => (
                    <div key={i} className="grid grid-cols-[1fr_auto] sm:grid-cols-[minmax(0,1fr)_6rem_5rem_5rem_6.5rem] items-center gap-x-3 gap-y-0.5 px-3 py-2 text-xs">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1 font-mono font-bold text-slate-900">
                          {l.group && <span className={`text-[9px] font-black rounded px-1 py-px mr-1 font-sans ${GROUP_TAG[l.group] || 'bg-slate-200'}`}>{l.group}</span>}
                          {l.sel.map((n, j) => <span key={j} className="inline-flex items-center">{j > 0 && <span className="text-slate-300 mx-0.5">{l.type === '馬単' || l.type === '3連単' ? '→' : '-'}</span>}<span className="bg-slate-100 rounded px-1.5 py-px">{n}</span></span>)}
                        </div>
                        <div className="text-[10px] text-slate-500 truncate mt-0.5">{l.sel.map(nm).join(' / ')}{l.note ? ` · ${l.note}` : ''}</div>
                      </div>
                      <div className="text-right sm:order-none">
                        <div className="font-mono font-extrabold text-slate-900 text-sm">{yen(l.amount)}</div>
                        {plan.adaptive && l.base_amount != null && Math.abs(l.amount - l.base_amount) >= 100 && (
                          <div className={`text-[9px] font-mono font-bold ${l.amount > l.base_amount ? 'text-emerald-600' : 'text-rose-500'}`}>
                            {l.amount > l.base_amount ? '▲' : '▼'}{Math.abs(l.amount - l.base_amount).toLocaleString()}<span className="font-normal text-slate-400 ml-0.5">基本{(l.base_amount / 1000).toFixed(1)}k</span>
                          </div>
                        )}
                      </div>
                      <div className="col-span-2 sm:col-span-1 flex sm:block gap-3 sm:text-right text-[11px] text-slate-500 font-mono">
                        <span>{l.odds.toFixed(1)}倍{!l.odds_is_real && <span className="text-[9px] text-amber-600 ml-0.5">推定</span>}{l.ref_odds && Math.abs(l.odds / l.ref_odds - 1) >= 0.05 && <span className={`text-[9px] ml-0.5 ${l.odds > l.ref_odds ? 'text-emerald-600' : 'text-rose-500'}`}>{l.odds > l.ref_odds ? '↑' : '↓'}{l.ref_odds.toFixed(1)}</span>}</span>
                        <span className="sm:hidden">的中 {(l.hit_prob * 100).toFixed(1)}%</span>
                        <span className="sm:hidden">払戻 {yen(l.payout)}</span>
                        <span className={`sm:hidden ${l.ev >= 1 ? 'text-emerald-600 font-bold' : ''}`}>期待値 {l.ev.toFixed(2)}</span>
                      </div>
                      <div className="hidden sm:block text-right text-[11px] font-mono text-slate-500">{(l.hit_prob * 100).toFixed(1)}%</div>
                      <div className="hidden sm:block text-right text-[11px] font-mono">
                        <div className="text-slate-700 font-bold">{yen(l.payout)}</div>
                        <div className={l.ev >= 1 ? 'text-emerald-600 font-bold' : 'text-slate-400'} title="100円買ったときに戻ってくる見込み額の割合（1.00で元が取れる計算）">期待値 {l.ev.toFixed(2)}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          {/* 着順パターン別の収支 */}
          <div className="px-4 sm:px-5 pb-5">
            <div className="eyebrow mb-2">着順パターン別の収支（起こりやすい順）</div>
            <div className="overflow-x-auto scroll-thin rounded-xl ring-1 ring-inset ring-slate-200">
              <table className="tbl">
                <thead><tr><th>1着 → 2着 → 3着</th><th className="!text-right">確率</th><th className="!text-right">払戻</th><th className="!text-right">収支</th></tr></thead>
                <tbody>
                  {plan.scenarios.map((s, i) => (
                    <tr key={i}>
                      <td className="whitespace-nowrap"><span className="font-mono font-bold">{s.order.join(' → ')}</span><span className="text-[10px] text-slate-400 ml-2 hidden sm:inline">{s.order.map(nm).join(' / ')}</span></td>
                      <td className="text-right font-mono text-slate-500">{(s.prob * 100).toFixed(1)}%</td>
                      <td className="text-right font-mono">{yen(s.return)}</td>
                      <td className={`text-right font-mono font-bold ${s.profit >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>{s.profit >= 0 ? '+' : ''}{s.profit.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[10px] text-slate-400 mt-2 leading-relaxed">
              的中率・期待値は総合レビューの勝率見立てにもとづく推定で、結果を保証するものではありません。ワイドは最低オッズで計算（実際はこれ以上）。「推定」付きのオッズは単勝オッズから算出した目安です。
              {plan.odds_fetched_at && ` 単勝オッズ: ${plan.odds_fetched_at}`}{plan.combo_odds_fetched_at && ` / 組み合わせオッズ: ${plan.combo_odds_fetched_at}`}（約5分ごとに自動更新）。{plan.adaptive && `金額は基本配分（${plan.ref_odds_at || '作成時'}のオッズ）から、配当が上がった買い目を増やし下がった買い目を減らすよう自動で調整しています（戦略A/B/Cの比率の変化は±20%まで）。`}発走直前に金額と配当をもう一度確認してください。
            </p>
          </div>
        </div>
      )}
    </div>
    </>
  )
}
