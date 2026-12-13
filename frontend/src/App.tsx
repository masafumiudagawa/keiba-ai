import { useState, useEffect } from 'react'
import PredictionTable from './pages/PredictionTable'
import RaceSimulation from './pages/RaceSimulation'
import BettingOptimizer from './pages/BettingOptimizer'
import HorseReviews from './pages/HorseReviews'
import Win5 from './pages/Win5'
import Records from './pages/Records'
import Guide from './pages/Guide'

interface RaceInfo {
  id: string; name: string; date: string; venue: string; distance: number; surface: string; grade: string
  post_time?: string; course_type?: string
}

// シンプルな線アイコン（絵文字より落ち着いた見た目に）
const Icon = ({ d }: { d: string }) => (
  <svg viewBox="0 0 24 24" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
)
const TABS = [
  { id: 'prediction', label: '予測一覧', icon: 'M4 19V9m6 10V5m6 14v-7m4 7H2' },
  { id: 'reviews', label: '出走馬レビュー', icon: 'M5 4h14v16H5zM9 8h6M9 12h6M9 16h3' },
  { id: 'simulation', label: 'シミュレーション', icon: 'M12 3a9 9 0 1 0 9 9M12 7v5l3 2M17 3h4v4' },
  { id: 'betting', label: '買い目最適化', icon: 'M3 7h18v10H3zM7 7v10M3 12h4m10-5v10' },
] as const
type TabId = typeof TABS[number]['id']
const TAB_DESC: Record<TabId, string> = {
  prediction: '全馬の勝率ランキング。「最終見立て」（総合判断）と「データモデル」（数値だけ）を切り替えて比較できます',
  reviews: '1頭ずつのレース内容・追切・予想家の評価と総合レビュー、最終結論と資金配分プラン',
  simulation: '最終見立ての勝率をもとにレースを500回走らせ、展開と着順の出方を確認',
  betting: '最終見立ての勝率とオッズを比べて、妙味のある馬・買い目を探す',
}

const GRADE_STYLE: Record<string, string> = {
  G1: 'bg-gradient-to-br from-gold-400 to-gold-600 text-ink-950',
  JpnI: 'bg-gradient-to-br from-gold-400 to-gold-600 text-ink-950',
  G2: 'bg-slate-200 text-slate-800', G3: 'bg-amber-700 text-white',
}
const gradeCls = (g: string) => GRADE_STYLE[g] || 'bg-white/15 text-white'

// 端末のローカル日付（UTCだと日本の朝9時までは前日扱いになるため）
function localToday() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
function daysUntil(date: string) {
  if (!date) return null
  const t = new Date(date + 'T00:00:00').getTime() - new Date(localToday() + 'T00:00:00').getTime()
  return Math.round(t / 86400000)
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('prediction')
  const [races, setRaces] = useState<RaceInfo[]>([])
  const [activeRace, setActiveRace] = useState<string>('')
  const [showAddRace, setShowAddRace] = useState(false)
  const [newRace, setNewRace] = useState({ name: '', date: '', venue: '', distance: 2000, surface: '芝', grade: 'G1' })

  useEffect(() => {
    fetch('/api/races').then(r => r.json()).then(d => {
      const list: RaceInfo[] = d.races || []
      setRaces(list)
      // 直近の開催予定レースを初期表示（なければ最新）
      const today = localToday()
      const upcoming = list.filter(r => r.date && r.date >= today).sort((a, b) => a.date.localeCompare(b.date))[0]
      const latest = [...list].sort((a, b) => b.date.localeCompare(a.date))[0]
      setActiveRace((upcoming || latest)?.id || '')
    }).catch(() => {})
  }, [])

  const currentRace = races.find(r => r.id === activeRace)
  const sortedRaces = [...races].sort((a, b) => b.date.localeCompare(a.date))
  const dLeft = currentRace ? daysUntil(currentRace.date) : null

  const addRace = async () => {
    if (!newRace.name) return
    const autoId = (newRace.name + '_' + (newRace.date?.slice(0, 4) || '2026'))
      .replace(/[^a-zA-Z0-9぀-鿿]/g, '_').toLowerCase()
    await fetch('/api/races', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: JSON.stringify({ ...newRace, id: autoId, trends: {} }),
    })
    const d = await (await fetch('/api/races')).json()
    setRaces(d.races || [])
    setActiveRace(autoId)
    setShowAddRace(false)
    setNewRace({ name: '', date: '', venue: '', distance: 2000, surface: '芝', grade: 'G1' })
  }

  const field = 'bg-white/10 border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-white placeholder-white/40 focus:outline-none focus:border-white/30'

  return (
    <div className="min-h-screen">
      {/* ── ヘッダー ── */}
      <header className="relative overflow-hidden bg-ink-950 text-white">
        <div className="pointer-events-none absolute inset-0 opacity-90"
          style={{ background: 'radial-gradient(60% 120% at 85% 0%, rgba(90,102,232,.35) 0%, transparent 60%), radial-gradient(40% 80% at 0% 100%, rgba(212,166,42,.12) 0%, transparent 70%)' }} />
        <div className="relative max-w-6xl mx-auto px-4 sm:px-6 pt-4 pb-5">
          {/* ロゴ行 */}
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-gold-400 to-gold-600 flex items-center justify-center shadow-md">
              <svg viewBox="0 0 24 24" className="w-5 h-5 text-ink-950" fill="currentColor"><path d="M19 6.5c-1-1.3-2.6-2-4.3-2-1.1 0-2 .3-2.9.8L9 3 7.6 4.4l1.9 2c-1.4 1.3-2.4 3.1-2.5 5.1L4 14.3l1.4 1.4 2.2-2c.4.9 1 1.7 1.8 2.3L8 20h2l1-3.2c.6.1 1.2.2 1.8.2.5 0 1-.1 1.5-.2L16 20h2l-1.4-4.3c1.9-1.2 3.1-3.3 3.1-5.7V8l1.3-.5-.6-1.9L19 6.5z"/></svg>
            </div>
            <div className="leading-tight">
              <div className="text-[15px] font-extrabold tracking-tight">KEIBA <span className="text-gold-400">AI</span></div>
              <div className="text-[10px] text-white/50 tracking-wider">データ × レース内容 × 予想家で読む</div>
            </div>
          </div>

          {/* レース切替 */}
          <div className="mt-4 flex gap-2 overflow-x-auto no-scrollbar -mx-4 px-4 sm:mx-0 sm:px-0">
            <button onClick={() => setActiveRace('__win5')}
              className={`shrink-0 text-left rounded-xl px-3 py-2 transition-all border ${activeRace === '__win5' ? 'bg-white text-ink-950 border-white shadow-lg' : 'bg-gold-400/10 border-gold-400/40 text-gold-300 hover:bg-gold-400/20'}`}>
              <div className="text-[13px] font-black whitespace-nowrap">WIN5</div>
              <div className={`text-[10px] mt-0.5 ${activeRace === '__win5' ? 'text-slate-500' : 'text-white/40'}`}>今週の5レース</div>
            </button>
            <button onClick={() => setActiveRace('__records')}
              className={`shrink-0 text-left rounded-xl px-3 py-2 transition-all border ${activeRace === '__records' ? 'bg-white text-ink-950 border-white shadow-lg' : 'bg-emerald-400/10 border-emerald-400/40 text-emerald-300 hover:bg-emerald-400/20'}`}>
              <div className="text-[13px] font-black whitespace-nowrap">成績</div>
              <div className={`text-[10px] mt-0.5 ${activeRace === '__records' ? 'text-slate-500' : 'text-white/40'}`}>AIと自分の回収率</div>
            </button>
            <button onClick={() => setActiveRace('__guide')}
              className={`shrink-0 text-left rounded-xl px-3 py-2 transition-all border ${activeRace === '__guide' ? 'bg-white text-ink-950 border-white shadow-lg' : 'bg-sky-400/10 border-sky-400/40 text-sky-300 hover:bg-sky-400/20'}`}>
              <div className="text-[13px] font-black whitespace-nowrap">データの見方</div>
              <div className={`text-[10px] mt-0.5 ${activeRace === '__guide' ? 'text-slate-500' : 'text-white/40'}`}>数字の意味と計算</div>
            </button>
            {sortedRaces.map(r => {
              const active = r.id === activeRace
              return (
                <button key={r.id} onClick={() => setActiveRace(r.id)}
                  className={`shrink-0 text-left rounded-xl px-3 py-2 transition-all border ${active ? 'bg-white text-ink-950 border-white shadow-lg' : 'bg-white/[0.04] border-white/10 text-white/80 hover:bg-white/10'}`}>
                  <div className="flex items-center gap-1.5">
                    <span className={`text-[9px] font-extrabold px-1.5 py-px rounded ${active ? gradeCls(r.grade) : 'bg-white/15 text-white'}`}>{r.grade}</span>
                    <span className="text-[13px] font-bold whitespace-nowrap">{r.name}</span>
                  </div>
                  <div className={`text-[10px] mt-0.5 font-mono ${active ? 'text-slate-500' : 'text-white/40'}`}>{r.date.replaceAll('-', '.')} · {r.venue}{r.surface}{r.distance}</div>
                </button>
              )
            })}
            <button onClick={() => setShowAddRace(!showAddRace)}
              className="shrink-0 rounded-xl px-3 py-2 border border-dashed border-white/20 text-white/60 hover:text-white hover:border-white/40 text-xs font-semibold">
              ＋ レース追加
            </button>
          </div>

          {showAddRace && (
            <div className="mt-3 rounded-xl bg-white/[0.06] border border-white/10 p-3 grid grid-cols-2 sm:grid-cols-7 gap-2 animate-fade-up">
              <input placeholder="レース名（例: 有馬記念）" value={newRace.name} onChange={e => setNewRace({ ...newRace, name: e.target.value })} className={`${field} col-span-2`} />
              <input type="date" value={newRace.date} onChange={e => setNewRace({ ...newRace, date: e.target.value })} className={field} />
              <input placeholder="競馬場" value={newRace.venue} onChange={e => setNewRace({ ...newRace, venue: e.target.value })} className={field} />
              <input type="number" placeholder="距離" value={newRace.distance} onChange={e => setNewRace({ ...newRace, distance: Number(e.target.value) })} className={field} />
              <select value={newRace.surface} onChange={e => setNewRace({ ...newRace, surface: e.target.value })} className={field}>
                <option value="芝">芝</option><option value="ダート">ダート</option>
              </select>
              <div className="flex gap-2">
                <select value={newRace.grade} onChange={e => setNewRace({ ...newRace, grade: e.target.value })} className={`${field} flex-1`}>
                  <option>G1</option><option>G2</option><option>G3</option><option>OP</option><option>L</option><option>条件</option>
                </select>
                <button onClick={addRace} className="bg-white text-ink-950 rounded-lg px-3 text-xs font-bold hover:bg-gold-300">追加</button>
              </div>
            </div>
          )}

          {/* 選択中レースのヒーロー */}
          {currentRace && (
            <div className="mt-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className={`text-[11px] font-extrabold px-2 py-0.5 rounded-md ${gradeCls(currentRace.grade)}`}>{currentRace.grade}</span>
                  <span className="text-xs text-white/50 font-mono">{currentRace.date.replaceAll('-', '.')}{currentRace.post_time ? ` ${currentRace.post_time} 発走` : ''}</span>
                </div>
                <h1 className="mt-1.5 text-2xl sm:text-3xl font-black tracking-tight">{currentRace.name}</h1>
                <div className="mt-1 text-sm text-white/60">
                  {currentRace.venue} {currentRace.surface}{currentRace.distance}m{currentRace.course_type ? `（${currentRace.course_type}）` : ''}
                </div>
              </div>
              {dLeft !== null && dLeft >= 0 && (
                <div className="text-right">
                  <div className="eyebrow !text-white/40">{dLeft === 0 ? 'RACE DAY' : 'COUNTDOWN'}</div>
                  <div className="text-3xl font-black font-mono text-gold-400 leading-none mt-1">{dLeft === 0 ? 'TODAY' : `${dLeft}`}<span className="text-sm text-white/50 ml-1">{dLeft === 0 ? '' : '日後'}</span></div>
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      {/* ── タブ ── */}
      {activeRace !== '__win5' && activeRace !== '__records' && activeRace !== '__guide' && <nav className="sticky top-0 z-50 bg-canvas/80 backdrop-blur-md border-b border-slate-200/70">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-2 overflow-x-auto no-scrollbar">
          <div className="seg">
            {TABS.map(tab => (
              <button key={tab.id} onClick={() => setActiveTab(tab.id)}
                className={`seg-item flex items-center gap-1.5 ${activeTab === tab.id ? 'seg-active' : ''}`}>
                <Icon d={tab.icon} />{tab.label}
              </button>
            ))}
          </div>
        </div>
        <div className="max-w-6xl mx-auto px-4 sm:px-6 pb-2 -mt-0.5 text-[11px] text-slate-500 truncate">{TAB_DESC[activeTab]}</div>
      </nav>}

      <main className="max-w-6xl mx-auto px-3 sm:px-6 py-5 sm:py-7">
        {activeRace === '__win5' ? <div className="animate-fade-up"><Win5 /></div> : activeRace === '__records' ? <div className="animate-fade-up"><Records /></div> : activeRace === '__guide' ? <div className="animate-fade-up"><Guide /></div> : !activeRace ? <div className="text-center py-24 text-slate-400 text-sm">レースを読み込み中…</div> : (
          <div key={`${activeRace}-${activeTab}`} className="animate-fade-up">
            {activeTab === 'prediction' && <PredictionTable raceId={activeRace} />}
            {activeTab === 'reviews' && <HorseReviews raceId={activeRace} />}
            {activeTab === 'simulation' && <RaceSimulation raceId={activeRace} />}
            {activeTab === 'betting' && <BettingOptimizer raceId={activeRace} />}
          </div>
        )}
      </main>

      <footer className="max-w-6xl mx-auto px-6 pb-10 text-[10px] text-slate-400">
        予想はデータと公開情報にもとづく参考情報です。馬券の購入はご自身の判断でお願いします。
      </footer>
    </div>
  )
}
