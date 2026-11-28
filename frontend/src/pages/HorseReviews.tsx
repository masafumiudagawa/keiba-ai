import { useEffect, useMemo, useState } from 'react'

// ── 型 ──
interface RaceRow {
  date?: string; race_name?: string; grade?: string; venue?: string; distance?: number; surface?: string; track?: string
  field_size?: number; finish?: number | null; popularity?: number | null; jockey?: string; time?: string; margin?: string
  passing?: string; last3f?: number | null; last3f_rank?: number | null; pace?: string; pace_detail?: string
  trouble?: string; content_grade?: number | null; content_comment?: string; jockey_comment?: string; sources?: string[]
}
interface Work { date?: string; course?: string; time?: string; last1f?: number | null; style?: string; partner?: string; eval?: string }
interface Training { week_before?: Work; final?: Work; trend?: string; grade?: string; trainer_comment?: string; body_weight_note?: string; sources?: string[] }
interface Review { grade?: string; headline?: string; summary?: string; strengths?: string[]; concerns?: string[]; aptitude?: Record<string, string>; verdict?: string }
interface Opinion { name: string; type?: string; mark: string; reason?: string | null; source?: string }
interface HorseR {
  horse_name: string; entry: Record<string, any>; profile: Record<string, any>; races: RaceRow[]; training: Training
  notes: string[]; review: Review; opinions: Opinion[]; expert_points: { points?: number; counts?: Record<string, number>; n_experts?: number }
  odds: { win?: number; popularity?: number }; scores: Record<string, number>
}
interface Expert { name: string; type?: string; published?: string; marks: Record<string, string>; honmei?: string; reason?: string; bets?: string; source?: string }
interface Conclusion { marks?: Record<string, string>; summary?: string; scenario?: string; bets?: { type: string; selection: string; note?: string }[] }
interface ResearchResp {
  config: any; horses: HorseR[]; experts: Expert[]; odds_fetched_at?: string
  weather?: { forecast?: string; track_condition?: string; note?: string; source?: string }
  pace_forecast?: { leaders?: string[]; expected_pace?: string; comment?: string }
  trends?: string[]; track_bias?: string; conclusion?: Conclusion
}

// ── 表示用定数 ──
const WAKU_BG: Record<number, string> = { 1: 'bg-white border border-slate-300 text-slate-800', 2: 'bg-gray-900 text-white', 3: 'bg-red-600 text-white', 4: 'bg-blue-600 text-white', 5: 'bg-yellow-400 text-gray-900', 6: 'bg-green-600 text-white', 7: 'bg-orange-500 text-white', 8: 'bg-pink-500 text-white' }
const GRADE_STYLE: Record<string, string> = {
  S: 'bg-gradient-to-br from-amber-400 to-orange-500 text-white', A: 'bg-red-600 text-white', B: 'bg-blue-600 text-white',
  C: 'bg-slate-500 text-white', D: 'bg-slate-300 text-slate-700',
}
const MARK_COLOR: Record<string, string> = { '◎': 'text-red-600', '○': 'text-blue-600', '〇': 'text-blue-600', '▲': 'text-amber-600', '☆': 'text-purple-600', '△': 'text-slate-600', '注': 'text-emerald-600' }
const PACE_LABEL: Record<string, [string, string]> = { S: ['スロー', 'bg-sky-100 text-sky-700'], M: ['平均', 'bg-slate-100 text-slate-600'], H: ['ハイ', 'bg-rose-100 text-rose-700'] }
const APT_COLOR: Record<string, string> = { '◎': 'bg-red-50 text-red-700 border-red-200', '○': 'bg-blue-50 text-blue-700 border-blue-200', '△': 'bg-amber-50 text-amber-700 border-amber-200', '×': 'bg-slate-100 text-slate-500 border-slate-200', '?': 'bg-slate-50 text-slate-400 border-slate-200' }
const GRADE_RANK: Record<string, number> = { S: 5, A: 4, B: 3, C: 2, D: 1 }

function contentChip(cg: number | null | undefined) {
  if (cg === null || cg === undefined) return null
  const map: Record<string, [string, string]> = {
    '2': ['着順以上に強い', 'bg-emerald-600 text-white'], '1': ['内容◯', 'bg-emerald-100 text-emerald-700'],
    '0': ['着順通り', 'bg-slate-100 text-slate-600'], '-1': ['恵まれた', 'bg-amber-100 text-amber-700'], '-2': ['着順ほど評価できず', 'bg-rose-600 text-white'],
  }
  const [label, cls] = map[String(Math.max(-2, Math.min(2, Math.round(cg))))]
  return <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold whitespace-nowrap ${cls}`}>{cg > 0 ? '+' : ''}{cg} {label}</span>
}

const Fin = ({ v }: { v?: number | null }) => {
  const bg = v === 1 ? 'bg-red-600 text-white' : v === 2 ? 'bg-blue-600 text-white' : v === 3 ? 'bg-green-600 text-white' : 'bg-slate-200 text-slate-600'
  return <span className={`w-7 h-7 rounded-full ${bg} text-xs font-bold inline-flex items-center justify-center shrink-0`}>{v ?? '-'}</span>
}

const Waku = ({ p, g }: { p: number; g: number }) => (
  <div className={`w-8 h-9 rounded flex flex-col items-center justify-center font-bold leading-tight shrink-0 ${WAKU_BG[p] || 'bg-slate-200'}`}>
    <div className="text-[8px] opacity-70">{p}枠</div><div className="text-sm">{g}</div>
  </div>
)

const Section = ({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) => (
  <div className="mt-4">
    <div className="flex items-center justify-between mb-2">
      <h4 className="text-xs font-bold text-slate-500 tracking-wider">{title}</h4>{right}
    </div>
    {children}
  </div>
)

const Sources = ({ urls }: { urls?: string[] }) => !urls?.length ? null : (
  <div className="flex flex-wrap gap-1 mt-1">
    {urls.map((u, i) => {
      let host = u
      try { host = new URL(u).hostname.replace('www.', '') } catch { /* keep raw */ }
      return <a key={i} href={u} target="_blank" rel="noreferrer" className="text-[10px] text-blue-600 hover:underline bg-blue-50 px-1.5 py-0.5 rounded">{host}</a>
    })}
  </div>
)

// ── 近走レース内容 ──
function RaceTimeline({ races }: { races: RaceRow[] }) {
  if (!races.length) return <div className="text-xs text-slate-400">近走データなし</div>
  return (
    <div className="space-y-2">
      {races.map((r, i) => {
        const pace = r.pace ? PACE_LABEL[r.pace] : null
        return (
          <div key={i} className="border border-slate-200 rounded-lg p-3 bg-slate-50/50">
            <div className="flex items-start gap-3">
              <Fin v={r.finish} />
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                  <span className="font-bold text-slate-800">{r.race_name}</span>
                  {r.grade && <span className="text-[10px] bg-red-600 text-white px-1 rounded">{r.grade}</span>}
                  <span className="text-xs text-slate-500">{r.date} {r.venue} {r.surface}{r.distance}m {r.track}</span>
                  {contentChip(r.content_grade)}
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1 text-[11px] text-slate-600">
                  {r.field_size && <span>{r.field_size}頭</span>}
                  {r.popularity && <span>{r.popularity}番人気</span>}
                  {r.jockey && <span>{r.jockey}</span>}
                  {r.time && <span>{r.time}{r.margin ? ` (${r.margin})` : ''}</span>}
                  {r.passing && <span>通過 <b>{r.passing}</b></span>}
                  {r.last3f && <span>上がり <b>{r.last3f}</b>{r.last3f_rank ? <span className={r.last3f_rank === 1 ? 'text-red-600 font-bold' : ''}>（{r.last3f_rank}位）</span> : null}</span>}
                  {pace && <span className={`px-1.5 rounded ${pace[1]}`}>{pace[0]}{r.pace_detail ? ` ${r.pace_detail}` : ''}</span>}
                </div>
                {r.trouble && r.trouble !== 'なし' && (/(不利|問題|ロス)[はも]?(特に)?なし|^なし/.test(r.trouble)
                  ? <div className="mt-1.5 text-[11px] text-slate-500 bg-slate-50 border border-slate-100 rounded px-2 py-1">✓ {r.trouble}</div>
                  : <div className="mt-1.5 text-[11px] text-rose-700 bg-rose-50 border border-rose-100 rounded px-2 py-1">⚠ {r.trouble}</div>
                )}
                {r.content_comment && <p className="mt-1.5 text-xs text-slate-700 leading-relaxed">{r.content_comment}</p>}
                {r.jockey_comment && <p className="mt-1 text-[11px] text-slate-500">💬 {r.jockey_comment}</p>}
                <Sources urls={r.sources} />
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ── 追切 ──
function WorkCard({ label, w }: { label: string; w?: Work }) {
  return (
    <div className="flex-1 border border-slate-200 rounded-lg p-3 bg-white min-w-0">
      <div className="text-[10px] font-bold text-slate-400">{label}</div>
      {!w || (!w.time && !w.eval && !w.course) ? <div className="text-xs text-slate-400 mt-1">情報なし</div> : (
        <>
          <div className="text-xs text-slate-500 mt-0.5">{w.date} {w.course}</div>
          <div className="text-base font-bold text-slate-800 font-mono">{w.time || '—'}{w.last1f ? <span className="text-sm text-slate-500"> - {w.last1f}</span> : null}</div>
          <div className="flex flex-wrap gap-1 mt-1">
            {w.style && <span className="text-[10px] bg-slate-100 px-1.5 rounded">{w.style}</span>}
            {w.partner && <span className="text-[10px] bg-slate-100 px-1.5 rounded">{w.partner}</span>}
          </div>
          {w.eval && <p className="text-xs text-slate-700 mt-1.5">{w.eval}</p>}
        </>
      )}
    </div>
  )
}

function TrainingBlock({ t }: { t: Training }) {
  const trendIcon = t.trend === '上昇' ? '↗' : t.trend === '下降' ? '↘' : t.trend === '平行' ? '→' : ''
  const trendCls = t.trend === '上昇' ? 'text-emerald-600' : t.trend === '下降' ? 'text-rose-600' : 'text-slate-500'
  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-2 items-stretch">
        <WorkCard label="1週前追切" w={t.week_before} />
        <div className={`self-center text-2xl font-bold ${trendCls}`} title={t.trend}>{trendIcon || '→'}</div>
        <WorkCard label="最終追切" w={t.final} />
      </div>
      <div className="flex flex-wrap items-center gap-2 mt-2">
        {t.grade && <span className={`px-2 py-0.5 rounded text-xs font-bold ${GRADE_STYLE[t.grade] || 'bg-slate-200'}`}>追切 {t.grade}</span>}
        {t.trend && <span className={`text-xs font-bold ${trendCls}`}>{t.trend}</span>}
      </div>
      {t.trainer_comment && <p className="text-xs text-slate-700 mt-2 bg-slate-50 rounded p-2">🗣 陣営: {t.trainer_comment}</p>}
      {t.body_weight_note && <p className="text-[11px] text-slate-500 mt-1">⚖ {t.body_weight_note}</p>}
      <Sources urls={t.sources} />
    </div>
  )
}

// ── 1頭分のカード ──
function HorseCard({ h, open, onToggle, conclusionMark }: { h: HorseR; open: boolean; onToggle: () => void; conclusionMark?: string }) {
  const rv = h.review || {}
  const e = h.entry || {}
  const counts = h.expert_points?.counts || {}
  return (
    <div className={`bg-white rounded-xl shadow-sm border ${open ? 'border-blue-300 ring-1 ring-blue-100' : 'border-slate-200'} overflow-hidden`}>
      <button onClick={onToggle} className="w-full text-left p-3 sm:p-4 flex items-start gap-3 hover:bg-slate-50">
        <Waku p={Number(e.post_position) || 0} g={Number(e.gate_number) || 0} />
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {conclusionMark && <span className={`text-xl font-black ${MARK_COLOR[conclusionMark] || ''}`}>{conclusionMark}</span>}
            <span className="font-bold text-slate-900 text-base">{h.horse_name}</span>
            <span className="text-xs text-slate-500">{e.sex}{e.age} {e.weight_carried}kg {e.jockey_name}</span>
            {h.profile?.running_style && <span className="text-[10px] bg-slate-100 text-slate-600 px-1.5 rounded">{h.profile.running_style}</span>}
          </div>
          {rv.headline && <div className="text-sm text-slate-700 mt-1 font-medium">{rv.headline}</div>}
          <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
            {h.races.slice(0, 5).map((r, i) => (
              <span key={i} title={`${r.race_name} ${r.finish ?? '-'}着`} className="inline-flex items-center gap-0.5">
                <Fin v={r.finish} />
                {r.content_grade ? <span className={`text-[9px] font-bold ${r.content_grade > 0 ? 'text-emerald-600' : 'text-rose-600'}`}>{r.content_grade > 0 ? '▲' : '▼'}</span> : null}
              </span>
            ))}
            <span className="mx-1 h-4 w-px bg-slate-200" />
            {Object.entries(counts).sort().map(([m, n]) => (
              <span key={m} className={`text-[11px] font-bold ${MARK_COLOR[m] || 'text-slate-500'}`}>{m}{n}</span>
            ))}
          </div>
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0">
          {rv.grade && <span className={`w-9 h-9 rounded-lg text-lg font-black flex items-center justify-center ${GRADE_STYLE[rv.grade] || 'bg-slate-200'}`}>{rv.grade}</span>}
          {h.odds?.win && <span className="text-[11px] text-slate-500 font-mono">{h.odds.win}倍 {h.odds.popularity}人気</span>}
        </div>
      </button>

      {open && (
        <div className="px-3 sm:px-5 pb-5 border-t border-slate-100">
          {/* 総合レビュー */}
          {(rv.summary || rv.strengths?.length || rv.concerns?.length) && (
            <Section title="総合レビュー">
              {rv.summary && <p className="text-sm text-slate-800 leading-relaxed">{rv.summary}</p>}
              <div className="grid sm:grid-cols-2 gap-2 mt-3">
                <div className="bg-emerald-50 border border-emerald-100 rounded-lg p-3">
                  <div className="text-[11px] font-bold text-emerald-700 mb-1">強み</div>
                  <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">{(rv.strengths || []).map((s, i) => <li key={i}>{s}</li>)}</ul>
                </div>
                <div className="bg-rose-50 border border-rose-100 rounded-lg p-3">
                  <div className="text-[11px] font-bold text-rose-700 mb-1">不安</div>
                  <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">{(rv.concerns || []).map((s, i) => <li key={i}>{s}</li>)}</ul>
                </div>
              </div>
              {rv.aptitude && (
                <div className="flex flex-wrap gap-1.5 mt-3">
                  {Object.entries(rv.aptitude).map(([k, v]) => (
                    <span key={k} className={`text-xs border rounded px-2 py-0.5 ${APT_COLOR[v] || APT_COLOR['?']}`}>{k} <b>{v}</b></span>
                  ))}
                </div>
              )}
              {rv.verdict && <div className="mt-3 text-sm font-bold text-blue-900 bg-blue-50 border-l-4 border-blue-500 px-3 py-2 rounded-r">結論: {rv.verdict}</div>}
            </Section>
          )}

          <Section title="近走のレース内容" right={<span className="text-[10px] text-slate-400">▲=着順以上の内容 ▼=恵まれた</span>}>
            <RaceTimeline races={h.races} />
          </Section>

          <Section title="追い切り（1週前 → 最終）">
            <TrainingBlock t={h.training || {}} />
          </Section>

          <Section title={`予想家の評価（${h.opinions.length}人が印）`}>
            {!h.opinions.length ? <div className="text-xs text-slate-400">印なし</div> : (
              <div className="space-y-1">
                {h.opinions.sort((a, b) => '◎○〇▲☆△注'.indexOf(a.mark) - '◎○〇▲☆△注'.indexOf(b.mark)).map((o, i) => (
                  <div key={i} className="flex gap-2 text-xs items-start">
                    <span className={`font-black w-4 text-center ${MARK_COLOR[o.mark] || ''}`}>{o.mark}</span>
                    <span className="font-medium text-slate-700 shrink-0">{o.name}</span>
                    {o.type && <span className="text-[10px] text-slate-400 shrink-0">{o.type}</span>}
                    {o.reason && <span className="text-slate-600">— {o.reason}</span>}
                  </div>
                ))}
              </div>
            )}
          </Section>

          {(h.profile?.career || h.profile?.tokyo2400_record || h.notes?.length) && (
            <Section title="プロフィール・メモ">
              <div className="text-xs text-slate-600 space-y-1">
                {(h.profile.sire || h.profile.dam_sire) && <div>血統: 父 {h.profile.sire} / 母父 {h.profile.dam_sire}</div>}
                {h.profile.trainer && <div>厩舎: {h.profile.trainer}{h.profile.owner ? ` / 馬主: ${h.profile.owner}` : ''}</div>}
                {h.profile.career && <div>戦績: {h.profile.career}</div>}
                {h.profile.tokyo2400_record && <div>東京芝2400m: {h.profile.tokyo2400_record}</div>}
                {h.notes?.length > 0 && <ul className="list-disc pl-4 mt-1 space-y-0.5">{h.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
              </div>
            </Section>
          )}
        </div>
      )}
    </div>
  )
}

// ── 予想家の印マトリクス ──
const MARK_ORDER = ['◎', '○', '▲', '☆', '△', '注']

function ExpertSummary({ horses, experts }: { horses: HorseR[]; experts: Expert[] }) {
  const [showAll, setShowAll] = useState(false)
  const [showReasons, setShowReasons] = useState(false)
  if (!experts.length) return null
  const rows = [...horses].sort((a, b) => (b.expert_points?.points || 0) - (a.expert_points?.points || 0))
  const maxPt = Math.max(...rows.map(h => h.expert_points?.points || 0), 1)
  const withReason = experts.filter(e => e.reason && e.honmei)
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <h3 className="font-bold text-slate-800 text-sm">予想家の印（{experts.length}人）</h3>
        <span className="text-[10px] text-slate-400">pt = ◎5 ○3 ▲2 ☆1.5 △1</span>
        <span className="flex-1" />
        <button onClick={() => setShowReasons(!showReasons)} className="text-xs text-blue-600 hover:underline">{showReasons ? '本命の根拠を閉じる' : `本命の根拠を見る（${withReason.length}）`}</button>
        <button onClick={() => setShowAll(!showAll)} className="text-xs text-blue-600 hover:underline">{showAll ? '全員の印を閉じる' : '全員の印を見る'}</button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-400">
              <th className="text-left font-medium py-1">馬名</th>
              {MARK_ORDER.map(m => <th key={m} className={`w-8 font-black ${MARK_COLOR[m]}`}>{m}</th>)}
              <th className="text-left font-medium pl-2">pt</th>
            </tr>
          </thead>
          <tbody>
            {rows.filter(h => (h.expert_points?.points || 0) > 0).map(h => {
              const c = h.expert_points?.counts || {}
              const pt = h.expert_points?.points || 0
              return (
                <tr key={h.horse_name} className="border-t border-slate-100">
                  <td className="py-1 whitespace-nowrap pr-2"><span className="text-slate-400 mr-1 inline-block w-4 text-right">{h.entry.gate_number}</span>{h.horse_name}</td>
                  {MARK_ORDER.map(m => <td key={m} className={`text-center font-mono ${c[m] ? 'text-slate-800 font-bold' : 'text-slate-300'}`}>{c[m] || '·'}</td>)}
                  <td className="pl-2 w-1/3 min-w-32">
                    <div className="flex items-center gap-2">
                      <div className="h-2.5 rounded-full bg-gradient-to-r from-blue-500 to-indigo-600" style={{ width: `${(pt / maxPt) * 100}%` }} />
                      <span className="font-mono text-slate-600">{pt}</span>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {showReasons && (
        <div className="mt-3 grid sm:grid-cols-2 gap-2">
          {withReason.map((e, i) => (
            <div key={i} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50/60">
              <div className="flex items-center gap-1.5 text-xs">
                <span className="font-black text-red-600">◎</span><b className="text-slate-800">{e.honmei}</b>
                <span className="text-slate-400">—</span>
                {e.source ? <a href={e.source} target="_blank" rel="noreferrer" className="text-blue-700 hover:underline">{e.name}</a> : <span>{e.name}</span>}
                {e.type && <span className="text-[10px] text-slate-400">{e.type}</span>}
              </div>
              <p className="text-[11px] text-slate-600 mt-1 leading-relaxed">{e.reason}</p>
              {e.bets && <p className="text-[10px] text-slate-500 mt-1">買い目: {e.bets}</p>}
            </div>
          ))}
        </div>
      )}
      {showAll && <div className="mt-3"><ExpertMatrix horses={horses} experts={experts} /></div>}
    </div>
  )
}

function ExpertMatrix({ horses, experts }: { horses: HorseR[]; experts: Expert[] }) {
  if (!experts.length) return null
  const rows = [...horses].sort((a, b) => (b.expert_points?.points || 0) - (a.expert_points?.points || 0))
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="text-xs border-collapse">
          <thead>
            <tr>
              <th className="sticky left-0 bg-white text-left pr-2 py-1 font-medium text-slate-500 min-w-28">馬名</th>
              <th className="px-1.5 text-slate-500 font-medium">pt</th>
              {experts.map((ex, i) => (
                <th key={i} className="px-1 py-1 font-medium text-slate-500 align-bottom">
                  <a href={ex.source} target="_blank" rel="noreferrer" title={`${ex.name}${ex.published ? ` (${ex.published})` : ''}`}
                    className="[writing-mode:vertical-rl] inline-block max-h-24 overflow-hidden hover:text-blue-600">{ex.name}</a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(h => (
              <tr key={h.horse_name} className="border-t border-slate-100">
                <td className="sticky left-0 bg-white pr-2 py-1 whitespace-nowrap"><span className="text-slate-400 mr-1">{h.entry.gate_number}</span>{h.horse_name}</td>
                <td className="px-1.5 text-center font-mono font-bold text-slate-700">{h.expert_points?.points ?? 0}</td>
                {experts.map((ex, i) => {
                  const m = ex.marks?.[h.horse_name]
                  return <td key={i} className={`text-center px-1 font-black ${m ? MARK_COLOR[m] || '' : ''} ${m === '◎' ? 'bg-red-50' : ''}`}>{m || ''}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ── ページ本体 ──
export default function HorseReviews({ raceId }: { raceId: string }) {
  const [data, setData] = useState<ResearchResp | null>(null)
  const [loading, setLoading] = useState(true)
  const [openSet, setOpenSet] = useState<Set<string>>(new Set())
  const [sort, setSort] = useState<'grade' | 'gate' | 'expert' | 'odds'>('grade')

  useEffect(() => {
    setLoading(true)
    fetch(`/api/races/${raceId}/research`).then(r => r.json()).then(setData).catch(() => setData(null)).finally(() => setLoading(false))
  }, [raceId])

  const horses = useMemo(() => {
    if (!data) return []
    const hs = [...data.horses]
    const gate = (h: HorseR) => Number(h.entry.gate_number) || 99
    if (sort === 'gate') hs.sort((a, b) => gate(a) - gate(b))
    if (sort === 'expert') hs.sort((a, b) => (b.expert_points?.points || 0) - (a.expert_points?.points || 0))
    if (sort === 'odds') hs.sort((a, b) => (a.odds?.win || 999) - (b.odds?.win || 999))
    if (sort === 'grade') hs.sort((a, b) => (GRADE_RANK[b.review?.grade || ''] || 0) - (GRADE_RANK[a.review?.grade || ''] || 0) || (b.scores.race_content || 0) - (a.scores.race_content || 0))
    return hs
  }, [data, sort])

  if (loading) return <div className="text-center py-20 text-slate-400">読み込み中...</div>
  if (!data || !data.horses.length) return <div className="text-center py-20 text-slate-400">このレースのレビューデータはまだありません</div>

  const hasResearch = data.horses.some(h => h.races.length || h.review?.grade)
  const c = data.conclusion
  const toggle = (n: string) => setOpenSet(s => { const t = new Set(s); if (t.has(n)) t.delete(n); else t.add(n); return t })

  return (
    <div className="space-y-4">
      {/* 結論 */}
      {c && (
        <div className="rounded-xl overflow-hidden shadow-md bg-gradient-to-br from-slate-900 via-blue-950 to-indigo-900 text-white p-4 sm:p-5">
          <div className="text-[11px] tracking-widest text-blue-200 font-bold">FINAL VERDICT</div>
          <div className="flex flex-wrap gap-x-5 gap-y-2 mt-2">
            {Object.entries(c.marks || {}).map(([name, m]) => (
              <div key={name} className="flex items-center gap-1.5">
                <span className="text-2xl font-black text-amber-300">{m}</span>
                <span className="font-bold">{name}</span>
              </div>
            ))}
          </div>
          {c.summary && <p className="text-sm text-blue-50 mt-3 leading-relaxed">{c.summary}</p>}
          {c.scenario && <p className="text-xs text-blue-200 mt-2">想定展開: {c.scenario}</p>}
          {!!c.bets?.length && (
            <div className="flex flex-wrap gap-2 mt-3">
              {c.bets.map((b, i) => (
                <span key={i} className="bg-white/10 border border-white/20 rounded-lg px-2.5 py-1 text-xs"><b className="text-amber-300">{b.type}</b> {b.selection}{b.note ? <span className="text-blue-200"> ({b.note})</span> : null}</span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* レース条件 */}
      <div className="grid sm:grid-cols-3 gap-3">
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-3">
          <div className="text-[11px] font-bold text-slate-400">天気・馬場</div>
          <div className="text-sm font-bold text-slate-800 mt-1">{data.weather?.forecast || '—'} / {data.weather?.track_condition || '—'}</div>
          {data.weather?.note && <p className="text-xs text-slate-600 mt-1">{data.weather.note}</p>}
          {data.track_bias && <p className="text-xs text-slate-600 mt-2 border-t border-slate-100 pt-2">🧭 {data.track_bias}</p>}
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-3">
          <div className="text-[11px] font-bold text-slate-400">展開予想</div>
          <div className="text-sm font-bold text-slate-800 mt-1">
            {data.pace_forecast?.expected_pace ? PACE_LABEL[data.pace_forecast.expected_pace]?.[0] || data.pace_forecast.expected_pace : '—'}ペース
            {data.pace_forecast?.leaders?.length ? <span className="font-normal text-xs text-slate-500"> 逃げ候補: {data.pace_forecast.leaders.join('・')}</span> : null}
          </div>
          {data.pace_forecast?.comment && <p className="text-xs text-slate-600 mt-1">{data.pace_forecast.comment}</p>}
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-3">
          <div className="text-[11px] font-bold text-slate-400">過去の傾向</div>
          <ul className="text-xs text-slate-600 mt-1 space-y-0.5 list-disc pl-4">{(data.trends || []).slice(0, 6).map((t, i) => <li key={i}>{t}</li>)}</ul>
        </div>
      </div>

      <ExpertSummary horses={data.horses} experts={data.experts} />

      {/* 一覧 */}
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-bold text-slate-800 text-sm mr-2">出走馬レビュー</h3>
        {([['grade', '評価順'], ['gate', '馬番順'], ['expert', '予想家pt順'], ['odds', '人気順']] as const).map(([k, l]) => (
          <button key={k} onClick={() => setSort(k)} className={`px-2.5 py-1 rounded-full text-xs border ${sort === k ? 'bg-blue-600 text-white border-blue-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>{l}</button>
        ))}
        <span className="flex-1" />
        <button onClick={() => setOpenSet(openSet.size ? new Set() : new Set(horses.map(h => h.horse_name)))} className="text-xs text-blue-600 hover:underline">
          {openSet.size ? 'すべて閉じる' : 'すべて開く'}
        </button>
      </div>
      {!hasResearch && <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">レース内容・追切の調査データを取り込み中です。</div>}
      <div className="space-y-2">
        {horses.map(h => (
          <HorseCard key={h.horse_name} h={h} open={openSet.has(h.horse_name)} onToggle={() => toggle(h.horse_name)} conclusionMark={c?.marks?.[h.horse_name]} />
        ))}
      </div>
      {data.odds_fetched_at && <div className="text-[10px] text-slate-400 text-right">オッズ取得: {data.odds_fetched_at}</div>}
    </div>
  )
}
