import { useEffect, useMemo, useState } from 'react'
import BetPlan from './BetPlan'
import { Waku as WakuBadge, Fin as FinBadge, MARK_COLOR, Loading, Empty } from '../ui'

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
interface Conclusion { marks?: Record<string, string>; summary?: string; scenario?: string; bets?: { type: string; selection: string; note?: string }[]; win_probs?: Record<string, number>; bet_plan?: unknown
  weight_adjust?: { fetched_at?: string; complete?: boolean; adjusted: { name: string; weight: number; diff: number; mult: number; label: string }[] } }
interface ResearchResp {
  config: any; horses: HorseR[]; experts: Expert[]; odds_fetched_at?: string
  weather?: { forecast?: string; track_condition?: string; note?: string; source?: string; confirmed_at?: string }
  pace_forecast?: { leaders?: string[]; expected_pace?: string; comment?: string }
  trends?: string[]; track_bias?: string; conclusion?: Conclusion
  weights?: { fetched_at?: string; complete?: boolean; by_name?: Record<string, BodyW> }
}
interface BodyW { weight: number; diff: number | null; diff_text?: string }

// ── 表示用定数 ──
const GRADE_STYLE: Record<string, string> = {
  S: 'bg-gradient-to-br from-gold-300 via-gold-400 to-gold-600 text-ink-950 shadow-[0_0_0_3px_rgba(212,166,42,.18)]',
  A: 'bg-ink-900 text-white', B: 'bg-brand-600 text-white',
  C: 'bg-slate-200 text-slate-700', D: 'bg-slate-100 text-slate-400',
}
const PACE_LABEL: Record<string, [string, string]> = { S: ['スロー', 'bg-sky-100 text-sky-700'], M: ['平均', 'bg-slate-100 text-slate-600'], H: ['ハイ', 'bg-rose-100 text-rose-700'] }
const APT_COLOR: Record<string, string> = { '◎': 'bg-rose-50 text-rose-700 border-rose-200', '○': 'bg-brand-50 text-brand-700 border-brand-200', '△': 'bg-amber-50 text-amber-700 border-amber-200', '×': 'bg-slate-100 text-slate-500 border-slate-200', '?': 'bg-slate-50 text-slate-400 border-slate-200' }
const GRADE_RANK: Record<string, number> = { S: 5, A: 4, B: 3, C: 2, D: 1 }

const PACE_DESC: Record<string, string> = { S: 'スロー（前半ゆっくり → 瞬発力勝負）', M: '平均（前後半ほぼ同じ流れ）', H: 'ハイ（前半が速い → 前の馬に厳しい）' }
const APT_LEGEND = '◎得意 ○問題なし △不安 ×苦手'

// 調査データに残った内部用の書き方を、読む人向けに直す（データ側でも scripts/tidy_research.py で整えている）
function humanize(s?: string | null): string {
  if (!s) return ''
  return s
    .replace(/\s*[(（]config[^)）]*[)）]/g, '')
    .replace(/gate_bias\s*[+-]?\d+/g, '')
    .replace(/netkeiba表記\s*/g, '')
    .replace(/前半3F\s*(\d{2}\.\d)\s*[-ー]\s*後半3F\s*(\d{2}\.\d)/g, '前半600m $1秒・後半600m $2秒')
    .replace(/(?<![\d.:→])(\d{1,2})-(\d{1,2})-(\d{1,2})-(\d{1,3})(?![\d.]|回|→|番手)/g, '1着$1回・2着$2回・3着$3回・着外$4回')
    .replace(/\s*[(（](本文未読|本文未取得)[)）]/g, '')
    .replace(/(?<![\d.])(\d\.\d)差(?!し)/g, '$1秒差')
    .replace(/netkeiba見出し/g, 'netkeiba')
    .replace(/前傾(ペース|ラップ)/g, '前半が速い$1').replace(/後傾(ペース|ラップ)/g, '後半が速い$1').replace(/ミドルペース/g, '平均ペース')
    .replace(/\(\s*\)|（\s*）/g, '')
    .trim()
}

// 「【実績・近走】…【追い切り】…」を見出しつきの段落に分ける
function splitTagged(s: string): { tag?: string; text: string }[] {
  const parts: { tag?: string; text: string }[] = []
  const re = /【([^】]{1,16})】/g
  let last = 0, tag: string | undefined, m: RegExpExecArray | null
  while ((m = re.exec(s))) {
    const t = s.slice(last, m.index).trim()
    if (t) parts.push({ tag, text: t })
    tag = m[1]; last = m.index + m[0].length
  }
  const t = s.slice(last).trim()
  if (t) parts.push({ tag, text: t })
  return parts
}

function Paragraphs({ text, className = '' }: { text: string; className?: string }) {
  const parts = splitTagged(humanize(text))
  return (
    <div className={`space-y-2 ${className}`}>
      {parts.map((p, i) => (
        <div key={i}>
          {p.tag && <div className="text-[10px] font-bold text-brand-700 mb-0.5">{p.tag}</div>}
          <p className="leading-relaxed">{p.text}</p>
        </div>
      ))}
    </div>
  )
}

// 着差（秒）を言葉に。1着のときはマイナス＝2着につけた差
function marginText(finish?: number | null, margin?: string) {
  const m = Number(margin)
  if (margin === undefined || margin === '' || Number.isNaN(m)) return ''
  if (finish === 1) return m < 0 ? `2着に${Math.abs(m).toFixed(1)}秒差` : '2着とほぼ同時（タイム差なし）'
  return m <= 0 ? '勝ち馬とタイム差なし' : `勝ち馬から${m.toFixed(1)}秒差`
}

function contentChip(cg: number | null | undefined) {
  if (cg === null || cg === undefined) return null
  const map: Record<string, [string, string]> = {
    '2': ['着順以上に強い内容', 'bg-emerald-600 text-white'], '1': ['着順より良い内容', 'bg-emerald-100 text-emerald-700'],
    '0': ['着順どおりの内容', 'bg-slate-100 text-slate-600'], '-1': ['展開に恵まれた', 'bg-amber-100 text-amber-700'], '-2': ['着順ほど評価できない', 'bg-rose-600 text-white'],
  }
  const [label, cls] = map[String(Math.max(-2, Math.min(2, Math.round(cg))))]
  return <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold whitespace-nowrap ${cls}`}>{label}</span>
}

const Fin = ({ v }: { v?: number | null }) => <FinBadge v={v} />

const Waku = ({ p, g }: { p: number; g: number }) => <WakuBadge p={p} g={g} />

const Section = ({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) => (
  <div className="mt-4">
    <div className="flex items-center justify-between mb-2">
      <h4 className="eyebrow !text-slate-500 !normal-case !tracking-wider">{title}</h4>{right}
    </div>
    {children}
  </div>
)

const Sources = ({ urls }: { urls?: string[] }) => !urls?.length ? null : (
  <div className="flex flex-wrap gap-1 mt-1">
    {urls.map((u, i) => {
      let host = u
      try { host = new URL(u).hostname.replace('www.', '') } catch { /* keep raw */ }
      return <a key={i} href={u} target="_blank" rel="noreferrer" className="text-[10px] text-slate-500 hover:text-brand-700 bg-slate-100 hover:bg-brand-50 px-1.5 py-0.5 rounded transition-colors">{host}</a>
    })}
  </div>
)

// 長文を数行で折りたたみ、クリックで全文
function Clamp({ text, lines = 3 }: { text: string; lines?: number }) {
  const [open, setOpen] = useState(false)
  const long = text.length > lines * 45
  return (
    <div className="mt-1">
      <div className="text-xs text-slate-600" style={open || !long ? undefined : { display: '-webkit-box', WebkitLineClamp: lines, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
        {text.includes('【') ? <Paragraphs text={text} /> : <p className="leading-relaxed">{text}</p>}
      </div>
      {long && <button onClick={() => setOpen(!open)} className="text-[11px] font-semibold text-brand-700 mt-0.5">{open ? '閉じる' : '続きを読む'}</button>}
    </div>
  )
}

// ── 近走レース内容 ──
function RaceTimeline({ races }: { races: RaceRow[] }) {
  if (!races.length) return <div className="text-xs text-slate-400">近走データなし</div>
  return (
    <div className="space-y-2">
      {races.map((r, i) => {
        const pace = r.pace ? PACE_LABEL[r.pace] : null
        const mt = marginText(r.finish, r.margin)
        const fin = r.finish ? `${r.finish}着` : (r.finish === 0 ? '' : '着順不明')
        return (
          <div key={i} className="rounded-xl p-3.5 bg-slate-50/70 ring-1 ring-inset ring-slate-200/70">
            <div className="flex items-start gap-3">
              <Fin v={r.finish} />
              <div className="flex-1 min-w-0">
                <div className="text-[11px] text-slate-500">{i === 0 ? '前走' : `${i + 1}走前`}・{r.date} {r.venue} {r.surface}{r.distance}m{r.track ? `（${r.track}）` : ''}</div>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm mt-0.5">
                  <span className="font-bold text-slate-800">{r.race_name}</span>
                  {r.grade && <span className="text-[10px] bg-red-600 text-white px-1 rounded">{r.grade}</span>}
                  <span className="font-extrabold text-slate-900">{fin}{r.field_size ? <span className="font-normal text-xs text-slate-500">／{r.field_size}頭</span> : null}</span>
                  {contentChip(r.content_grade)}
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1.5 text-[11px] text-slate-600">
                  {r.popularity && <span>{r.popularity}番人気</span>}
                  {r.jockey && <span>騎手 {r.jockey}</span>}
                  {r.time && <span>タイム {r.time}{mt ? `（${mt}）` : ''}</span>}
                  {r.passing && <span>位置取り <b>{r.passing.replace(/-/g, '→')}</b>番手</span>}
                  {r.last3f && <span>上がり3F <b>{r.last3f}秒</b>{r.last3f_rank ? <span className={r.last3f_rank === 1 ? 'text-red-600 font-bold' : ''}>（メンバー{r.last3f_rank}位）</span> : null}</span>}
                </div>
                {pace && (
                  <div className="mt-1.5 text-[11px] text-slate-600 flex gap-1.5 items-start">
                    <span className={`px-1.5 rounded font-bold shrink-0 ${pace[1]}`}>ペース：{PACE_DESC[r.pace!] || pace[0]}</span>
                  </div>
                )}
                {r.pace_detail && <Clamp text={humanize(r.pace_detail)} lines={2} />}
                {r.trouble && r.trouble !== 'なし' && (/(不利|問題|ロス)[はも]?(特に)?なし|^なし/.test(r.trouble)
                  ? <div className="mt-1.5 text-[11px] text-slate-500 bg-slate-50 border border-slate-100 rounded px-2 py-1">✓ {humanize(r.trouble).replace(/^なし[(（](.*?)[)）]?$/, '不利なし（$1）')}</div>
                  : <div className="mt-1.5 text-[11px] text-rose-700 bg-rose-50 border border-rose-100 rounded px-2 py-1">⚠ {humanize(r.trouble)}</div>
                )}
                {r.content_comment && <p className="mt-1.5 text-xs text-slate-700 leading-relaxed">{humanize(r.content_comment)}</p>}
                {r.jockey_comment && <p className="mt-1 text-[11px] text-slate-500">💬 {humanize(r.jockey_comment)}</p>}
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
    <div className="flex-1 rounded-xl p-3.5 bg-white ring-1 ring-inset ring-slate-200 min-w-0">
      <div className="text-[10px] font-bold text-slate-400">{label}</div>
      {!w || (!w.time && !w.eval && !w.course) ? <div className="text-xs text-slate-400 mt-1">情報なし</div> : (
        <>
          <div className="text-xs text-slate-500 mt-0.5">{w.date} {w.course}</div>
          <div className="text-base font-bold text-slate-800 font-mono">{w.time || '—'}{w.last1f ? <span className="text-sm text-slate-500"> - {w.last1f}</span> : null}</div>
          <div className="flex flex-wrap gap-1 mt-1">
            {w.style && <span className="text-[10px] bg-slate-100 px-1.5 rounded">{w.style}</span>}
            {w.partner && <span className="text-[10px] bg-slate-100 px-1.5 rounded">{w.partner}</span>}
          </div>
          {w.eval && <p className="text-xs text-slate-700 mt-1.5">{humanize(w.eval)}</p>}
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
      {t.trainer_comment && <p className="text-xs text-slate-700 mt-2 bg-slate-50 rounded p-2">🗣 陣営: {humanize(t.trainer_comment)}</p>}
      {t.body_weight_note && <p className="text-[11px] text-slate-500 mt-1">⚖ {t.body_weight_note}</p>}
      <Sources urls={t.sources} />
    </div>
  )
}

// ── 1頭分のカード ──
function HorseCard({ h, open, onToggle, conclusionMark, winProb, bw }: { h: HorseR; open: boolean; onToggle: () => void; conclusionMark?: string; winProb?: number; bw?: BodyW }) {
  const rv = h.review || {}
  const e = h.entry || {}
  const counts = h.expert_points?.counts || {}
  return (
    <div className={`card card-hover overflow-hidden ${open ? 'ring-2 ring-brand-200' : ''}`}>
      <button onClick={onToggle} className="w-full text-left p-4 sm:p-5 flex items-start gap-3.5">
        <Waku p={Number(e.post_position) || 0} g={Number(e.gate_number) || 0} />
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {conclusionMark && <span className={`text-xl font-black ${MARK_COLOR[conclusionMark] || ''}`}>{conclusionMark}</span>}
            <span className="font-extrabold text-slate-900 text-[17px] tracking-tight">{h.horse_name}</span>
            <span className="text-xs text-slate-500">{e.sex}{e.age} {e.weight_carried}kg {e.jockey_name}</span>
            {h.profile?.running_style && <span className="text-[10px] bg-slate-100 text-slate-600 px-1.5 rounded">{h.profile.running_style}</span>}
            {bw && <span className={`text-[10px] font-mono font-bold px-1.5 rounded ${bw.diff != null && Math.abs(bw.diff) >= 10 ? 'bg-rose-100 text-rose-700' : 'bg-sky-50 text-sky-700'}`}>{bw.weight}kg({bw.diff_text || '-'})</span>}
          </div>
          {rv.headline && <div className="text-sm text-slate-700 mt-1 font-medium">{humanize(rv.headline)}</div>}
          <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
            {h.races.length > 0 && <span className="text-[10px] text-slate-400">近{Math.min(5, h.races.length)}走（左が前走）</span>}
            {h.races.slice(0, 5).map((r, i) => (
              <span key={i} title={`${r.race_name} ${r.finish ?? '-'}着${r.field_size ? `／${r.field_size}頭` : ''}`} className="inline-flex items-center gap-0.5">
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
          {rv.grade && <span className={`w-11 h-11 rounded-xl text-xl font-black flex items-center justify-center ${GRADE_STYLE[rv.grade] || 'bg-slate-200'}`}>{rv.grade}</span>}
          {winProb !== undefined && <span className="text-[11px] font-mono font-bold text-brand-700">勝率 {(winProb * 100).toFixed(1)}%</span>}
          {h.odds?.win && <span className="text-[11px] text-slate-500 font-mono">{h.odds.win}倍 {h.odds.popularity}人気</span>}
        </div>
      </button>

      {open && (
        <div className="px-4 sm:px-6 pb-6 border-t border-slate-100 animate-fade-up">
          {/* 総合レビュー */}
          {(rv.summary || rv.strengths?.length || rv.concerns?.length) && (
            <Section title="総合レビュー">
              {rv.verdict && <div className="mb-3 text-sm font-bold text-brand-900 bg-brand-50 border-l-4 border-brand-600 px-3 py-2.5 rounded-r-lg">結論: {humanize(rv.verdict)}</div>}
              {rv.summary && <Paragraphs text={rv.summary} className="text-sm text-slate-800" />}
              <div className="grid sm:grid-cols-2 gap-2 mt-3">
                <div className="bg-emerald-50/70 ring-1 ring-inset ring-emerald-100 rounded-xl p-3.5">
                  <div className="text-[11px] font-bold text-emerald-700 mb-1">強み</div>
                  <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">{(rv.strengths || []).map((s, i) => <li key={i}>{humanize(s)}</li>)}</ul>
                </div>
                <div className="bg-rose-50/70 ring-1 ring-inset ring-rose-100 rounded-xl p-3.5">
                  <div className="text-[11px] font-bold text-rose-700 mb-1">不安</div>
                  <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">{(rv.concerns || []).map((s, i) => <li key={i}>{humanize(s)}</li>)}</ul>
                </div>
              </div>
              {rv.aptitude && (
                <div className="flex flex-wrap items-center gap-1.5 mt-3">
                  <span className="text-[10px] text-slate-400 mr-1">今回の条件への適性</span>
                  {Object.entries(rv.aptitude).map(([k, v]) => (
                    <span key={k} className={`text-xs border rounded px-2 py-0.5 ${APT_COLOR[v] || APT_COLOR['?']}`}>{k} <b>{v}</b></span>
                  ))}
                  <span className="text-[10px] text-slate-400 ml-1">（{APT_LEGEND}）</span>
                </div>
              )}
            </Section>
          )}

          <Section title="近走のレース内容" right={<span className="text-[10px] text-slate-400">新しい順。上の一覧の▲は着順以上の内容、▼は展開に恵まれた走り</span>}>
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
                    {o.reason && <span className="text-slate-600">— {humanize(o.reason)}</span>}
                  </div>
                ))}
              </div>
            )}
          </Section>

          {(h.profile?.career || h.profile?.tokyo2400_record || h.profile?.course_record || h.notes?.length) && (
            <Section title="プロフィール・メモ">
              <div className="text-xs text-slate-600 space-y-1">
                {(h.profile.sire || h.profile.dam_sire) && <div>血統: 父 {h.profile.sire} / 母父 {h.profile.dam_sire}</div>}
                {h.profile.trainer && <div>厩舎: {h.profile.trainer}{h.profile.owner ? ` / 馬主: ${h.profile.owner}` : ''}</div>}
                {h.profile.career && <div>戦績: {humanize(h.profile.career)}</div>}
                {h.profile.tokyo2400_record && <div>東京芝2400m: {h.profile.tokyo2400_record}</div>}
                {h.profile.course_record && <div>コース成績: {humanize(h.profile.course_record)}</div>}
                {h.notes?.length > 0 && <ul className="list-disc pl-4 mt-1 space-y-0.5">{h.notes.map((n, i) => <li key={i}>{humanize(n)}</li>)}</ul>}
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
  const nMarked = experts.filter(e => Object.keys(e.marks || {}).length).length
  if (!nMarked) return (
    <div className="card p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-bold text-slate-800 text-sm">予想家・記事の見立て（{experts.length}件）</h3>
        <span className="text-[11px] text-slate-500">印（◎○▲）はまだ公開されていません。多くは前日〜当日に出るので、出しだい自動で取り込みます</span>
        <span className="flex-1" />
        <button onClick={() => setShowReasons(!showReasons)} className="text-xs font-semibold text-brand-700 hover:text-brand-900">{showReasons ? '閉じる' : `中身を見る（${experts.filter(e => e.reason).length}）`}</button>
      </div>
      {showReasons && (
        <div className="mt-3 grid sm:grid-cols-2 gap-2">
          {experts.filter(e => e.reason).map((e, i) => (
            <div key={i} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50/60">
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                {e.honmei && <><span className="font-black text-red-600">◎</span><b className="text-slate-800">{e.honmei}</b><span className="text-slate-400">—</span></>}
                {e.source ? <a href={e.source} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{e.name}</a> : <span>{e.name}</span>}
                {e.type && <span className="text-[10px] text-slate-400">{e.type}</span>}
                {e.published && <span className="text-[10px] text-slate-400">{e.published}</span>}
              </div>
              <p className="text-[11px] text-slate-600 mt-1 leading-relaxed">{humanize(e.reason)}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
  return (
    <div className="card p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <h3 className="font-bold text-slate-800 text-sm">予想家の印（{experts.length}人）</h3>
        <span className="text-[10px] text-slate-400">pt＝印の重みの合計（◎5 ○3 ▲2 ☆1.5 △1）</span>
        <span className="flex-1" />
        <button onClick={() => setShowReasons(!showReasons)} className="text-xs font-semibold text-brand-700 hover:text-brand-900">{showReasons ? '本命の根拠を閉じる' : `本命の根拠を見る（${withReason.length}）`}</button>
        <button onClick={() => setShowAll(!showAll)} className="text-xs font-semibold text-brand-700 hover:text-brand-900">{showAll ? '全員の印を閉じる' : '全員の印を見る'}</button>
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
                      <div className="h-2 rounded-full bg-gradient-to-r from-brand-400 to-brand-700" style={{ width: `${(pt / maxPt) * 100}%` }} />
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
                {e.source ? <a href={e.source} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{e.name}</a> : <span>{e.name}</span>}
                {e.type && <span className="text-[10px] text-slate-400">{e.type}</span>}
              </div>
              <p className="text-[11px] text-slate-600 mt-1 leading-relaxed">{humanize(e.reason)}</p>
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

  if (loading) return <Loading />
  if (!data || !data.horses.length) return <Empty>このレースのレビューデータはまだありません</Empty>

  const hasResearch = data.horses.some(h => h.races.length || h.review?.grade)
  const c = data.conclusion
  const toggle = (n: string) => setOpenSet(s => { const t = new Set(s); if (t.has(n)) t.delete(n); else t.add(n); return t })

  return (
    <div className="space-y-4">
      {/* 結論 */}
      {c && (
        <div className="card-dark overflow-hidden p-5 sm:p-6">
          <div className="eyebrow !text-gold-300">FINAL VERDICT · 最終結論</div>
          <div className="flex flex-wrap gap-x-5 gap-y-2 mt-2">
            {Object.entries(c.marks || {}).map(([name, m]) => (
              <div key={name} className="flex items-center gap-1.5">
                <span className="text-2xl font-black text-gold-400">{m}</span>
                <span className="font-bold text-[15px]">{name}</span>
              </div>
            ))}
          </div>
          {c.summary && <Paragraphs text={c.summary} className="text-sm text-white/85 mt-4 [&_.text-brand-700]:!text-gold-300" />}
          {c.scenario && <p className="text-xs text-white/55 mt-2 leading-relaxed">想定展開: {humanize(c.scenario)}</p>}
          <div className="mt-3 rounded-lg bg-white/[0.06] border border-white/10 px-3 py-2 text-xs text-white/80 leading-relaxed">
            <b className="text-gold-300 mr-1.5">馬体重</b>
            {!data.weights?.fetched_at ? '発表（発走の約70分前）されるとサーバーが自動で取り込み、増減±10kg以上の馬は勝率を下げて買い目まで自動で反映します。'
              : !c.weight_adjust?.adjusted?.length ? `${data.weights.fetched_at.slice(11, 16)} 発表分を反映済み。±10kg以上の大きな増減はなく、見立ての変更はありません。`
              : <>{data.weights.fetched_at.slice(11, 16)} 発表分を反映済み。{c.weight_adjust.adjusted.map(a => `${a.name} ${a.weight}kg(${a.diff > 0 ? '+' : ''}${a.diff}) → 勝率×${a.mult}`).join(' / ')}（買い目にも反映）</>}
          </div>
          {!!c.bets?.length && !c.bet_plan && (
            <div className="flex flex-wrap gap-2 mt-3">
              {c.bets.map((b, i) => (
                <span key={i} className="bg-white/[0.07] border border-white/10 rounded-lg px-3 py-1.5 text-xs font-mono"><b className="text-gold-300 font-sans mr-1">{b.type}</b> {b.selection}{b.note ? <span className="text-white/50"> ({b.note})</span> : null}</span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 資金配分プラン */}
      <BetPlan raceId={raceId} />

      {/* レース条件 */}
      <div className="grid sm:grid-cols-3 gap-3">
        <div className="card p-3">
          <div className="eyebrow">天気・馬場</div>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-2xl font-black text-emerald-600">{data.weather?.track_condition || '—'}</span>
            <span className="text-xs text-slate-500">{data.weather?.confirmed_at ? `当日確定（${data.weather.confirmed_at.slice(11, 16)}）` : '想定馬場'}</span>
          </div>
          {data.weather?.forecast && <Clamp text={data.weather.forecast} lines={2} />}
          {data.weather?.note && <Clamp text={humanize(data.weather.note)} lines={2} />}
          {data.track_bias && <div className="mt-2 pt-2 border-t border-slate-100"><div className="eyebrow mb-1">馬場傾向</div><Clamp text={humanize(data.track_bias)} lines={4} /></div>}
        </div>
        <div className="card p-3">
          <div className="eyebrow">展開予想</div>
          <div className="text-sm font-bold text-slate-800 mt-1">
            {data.pace_forecast?.expected_pace ? PACE_LABEL[data.pace_forecast.expected_pace]?.[0] || data.pace_forecast.expected_pace : '—'}ペース
            {data.pace_forecast?.leaders?.length ? <span className="font-normal text-xs text-slate-500"> 逃げ候補: {data.pace_forecast.leaders.join('・')}</span> : null}
          </div>
          {data.pace_forecast?.comment && <Clamp text={humanize(data.pace_forecast.comment)} lines={6} />}
        </div>
        <div className="card p-3">
          <div className="eyebrow">過去の傾向</div>
          <div className="text-[10px] text-slate-400 mt-0.5">過去10年。「1着4回・2着3回・3着0回・着外3回」＝10回走って3着以内が7回</div>
          <div className="mt-2 space-y-2">
            {(data.trends || []).map((t, i) => {
              const h = humanize(t)
              const m = h.match(/^([^:：]{1,12})[:：]\s*(.*)$/)
              return (
                <div key={i}>
                  {m && <div className="text-[11px] font-bold text-slate-700">{m[1]}</div>}
                  <Clamp text={m ? m[2] : h} lines={3} />
                </div>
              )
            })}
          </div>
        </div>
      </div>

      <ExpertSummary horses={data.horses} experts={data.experts} />

      {/* 一覧 */}
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-lg font-extrabold tracking-tight text-slate-900 mr-2">出走馬レビュー</h3>
        <div className="seg">
          {([['grade', '評価順'], ['gate', '馬番順'], ['expert', '予想家pt順'], ['odds', '人気順']] as const).map(([k, l]) => (
            <button key={k} onClick={() => setSort(k)} className={`seg-item ${sort === k ? 'seg-active' : ''}`}>{l}</button>
          ))}
        </div>
        <span className="flex-1" />
        <button onClick={() => setOpenSet(openSet.size ? new Set() : new Set(horses.map(h => h.horse_name)))} className="btn btn-ghost">
          {openSet.size ? 'すべて閉じる' : 'すべて開く'}
        </button>
      </div>
      {!hasResearch && <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">レース内容・追切の調査データを取り込み中です。</div>}
      <div className="space-y-2">
        {horses.map(h => (
          <HorseCard key={h.horse_name} h={h} open={openSet.has(h.horse_name)} onToggle={() => toggle(h.horse_name)} conclusionMark={c?.marks?.[h.horse_name]} winProb={c?.win_probs?.[h.horse_name]} bw={data.weights?.by_name?.[h.horse_name]} />
        ))}
      </div>
      {data.odds_fetched_at && <div className="text-[10px] text-slate-400 text-right">オッズ取得: {data.odds_fetched_at}</div>}
    </div>
  )
}
