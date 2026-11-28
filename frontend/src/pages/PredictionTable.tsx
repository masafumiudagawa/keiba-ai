import { useEffect, useState, useMemo } from 'react'
import HorseDetail from './HorseDetail'
import { Waku, Fin, Mark, Loading, Empty, Bar } from '../ui'


// UIスライダー: グループ単位。各グループが複数のscoreキーに適用される
const WEIGHT_GROUPS = [
  { key: 'age', label: '馬齢', scores: ['age'] },
  { key: 'recent', label: '近走', scores: ['last_finish', 'second_last_finish'] },
  { key: 'g1', label: 'G1', scores: ['g1_wins', 'g1_places'] },
  { key: 'winrate', label: '勝率', scores: ['career_win_rate'] },
  { key: 'distance', label: '距離', scores: ['distance_aptitude'] },
  { key: 'venue', label: 'コース', scores: ['venue_experience'] },
  { key: 'jockey', label: '騎手', scores: ['jockey_g1', 'jockey_win_rate'] },
  { key: 'last3f', label: '3F', scores: ['last_3f'] },
  { key: 'speed', label: '能力', scores: ['speed_figure'] },
  { key: 'pedigree', label: '血統', scores: ['pedigree_distance', 'pedigree_venue', 'pedigree_heavy'] },
  { key: 'opinion', label: '世論', scores: ['youtube', 'news'] },
  { key: 'training', label: '調教', scores: ['training'] },
  { key: 'style', label: '脚質', scores: ['running_style'] },
  { key: 'h2h', label: '対戦', scores: ['head_to_head'] },
  { key: 'rest', label: '休養', scores: ['rest'] },
  { key: 'trainer', label: '厩舎', scores: ['trainer_score'] },
  { key: 'weight', label: '体重', scores: ['weight_trend'] },
  { key: 'gate', label: '枠番', scores: ['gate_bias', 'exchange_bonus'] },
  // 定性リサーチ（research/*.json があるレースのみ値が入る）
  { key: 'content', label: '内容', scores: ['race_content'] },
  { key: 'oikiri', label: '追切', scores: ['training_grade'] },
  { key: 'expert', label: '予想家', scores: ['expert_consensus'] },
  { key: 'review', label: '総評', scores: ['review_grade'] },
]
// scoreキー → グループキーの逆引きマップ
const SCORE_TO_GROUP: Record<string, string> = {}
WEIGHT_GROUPS.forEach(g => g.scores.forEach(s => { SCORE_TO_GROUP[s] = g.key }))

// 互換用: HorseDetailに渡す用
const WEIGHT_CATEGORIES = WEIGHT_GROUPS.map(g => ({ key: g.key, label: g.label }))

const PRESETS: Record<string, Record<string, number>> = {
  standard: Object.fromEntries(WEIGHT_GROUPS.map(g => [g.key, 1.0])),
  data: { age:1,recent:1.3,g1:1.3,winrate:1.2,distance:1.2,venue:1,jockey:1,last3f:1.5,speed:1.5,pedigree:1,opinion:0.3,training:0.8,style:1,h2h:1.2,rest:1,trainer:0.8,weight:1,gate:1,content:1,oikiri:0.8,expert:0.3,review:0.5 },
  upset: { age:0.5,recent:0.5,g1:0.3,winrate:0.5,distance:1,venue:1.5,jockey:0.5,last3f:2,speed:1.5,pedigree:1.2,opinion:0.2,training:1.5,style:1.5,h2h:0.5,rest:1.2,trainer:0.5,weight:1,gate:1.5,content:1.8,oikiri:1.5,expert:0.2,review:1 },
  pedigree: { age:0.8,recent:0.8,g1:1,winrate:0.8,distance:1.3,venue:1,jockey:0.8,last3f:1,speed:1,pedigree:2,opinion:0.3,training:0.8,style:1,h2h:0.8,rest:1,trainer:1,weight:1,gate:1,content:1,oikiri:0.8,expert:0.3,review:0.8 },
  jockey: { age:1,recent:1,g1:1,winrate:1,distance:1,venue:1.2,jockey:2,last3f:1,speed:1,pedigree:0.8,opinion:0.5,training:1.2,style:1,h2h:1,rest:1,trainer:1.2,weight:1,gate:1,content:1,oikiri:1.2,expert:0.5,review:1 },
  course: { age:0.8,recent:1,g1:0.8,winrate:1,distance:1.8,venue:2,jockey:1,last3f:1.2,speed:1,pedigree:1.3,opinion:0.3,training:1,style:1.2,h2h:1,rest:1,trainer:1,weight:1,gate:1.5,content:1.2,oikiri:1,expert:0.3,review:1 },
  // レース内容・追切・総評を重視（数字だけで判断しない）
  insight: { age:0.8,recent:0.6,g1:1,winrate:0.8,distance:1,venue:1,jockey:1,last3f:1,speed:1,pedigree:0.8,opinion:0.3,training:0.3,style:1,h2h:0.8,rest:1,trainer:0.8,weight:1,gate:1,content:2,oikiri:1.5,expert:1,review:1.5 },
}

interface Recent { date:string;venue:string;race:string;dist:number;finish:number|string;grade:string;time:string;last3f:string;passing:string }
interface Horse { horse_name:string;jockey:string;age:number;sex:string;sire:string;dam_sire:string;trainer:string;gate_number:number;post_position:number;weight:string;running_style_label:string;career:string;owner:string;coat_color:string;english_name:string;total_prize:string;netkeiba_id:string;recent_5:Recent[];scores:Record<string,number>;raw:Record<string,any> }

export default function PredictionTable({ raceId }: { raceId: string }) {
  const [features, setFeatures] = useState<Horse[]>([])
  const [, setConfig] = useState<any>(null)
  const [weather, setWeather] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [weights, setWeights] = useState<Record<string, number>>(PRESETS.standard)
  const [showWeights, setShowWeights] = useState(false)
  const [expanded, setExpanded] = useState<string|null>(null)
  const [selectedHorse, setSelectedHorse] = useState<string|null>(null)
  const [hasFinal, setHasFinal] = useState(false)
  // final: 総合レビューの最終見立て（全機能で共通） / data: 数値データだけのモデル（ウェイト調整可）
  const [view, setView] = useState<'final' | 'data'>('final')

  useEffect(() => { setLoading(true); fetch(`/api/races/${raceId}/features`).then(r=>r.json()).then(d=>{setFeatures(d.features||[]);setConfig(d.config||{});setWeather(d.weather||null);setHasFinal(!!d.has_final);setView(d.has_final?'final':'data')}).catch(()=>{}).finally(()=>setLoading(false)) }, [raceId])

  const ranked = useMemo(() => {
    if(!features.length) return []
    const scored = features.map(h=>{const total=Object.entries(h.scores).reduce((s,[k,v])=>s+v*(weights[SCORE_TO_GROUP[k]||k]??1),0);return{...h,total}})
    const mn=Math.min(...scored.map(s=>s.total)),mx=Math.max(...scored.map(s=>s.total)),rng=mx-mn
    const wp=rng>0?scored.map(s=>({...s,prob:(s.total-mn)/rng})):scored.map(s=>({...s,prob:1/scored.length}))
    const ps=wp.reduce((s,h)=>s+h.prob,0)||1
    const withData=wp.map(s=>({...s,dataProb:s.prob/ps}))
    // データモデルの順位
    const dataRank=new Map([...withData].sort((a,b)=>b.dataProb-a.dataProb).map((h,i)=>[h.horse_name,i+1]))
    const useFinal = view==='final' && hasFinal
    const f=withData.map(h=>({...h,prob:useFinal?Number(h.raw.final_win_prob||0):h.dataProb,dataRank:dataRank.get(h.horse_name)||0})).sort((a,b)=>b.prob-a.prob)
    const marks=['◎','○','▲','△','△']
    return f.map((h,i)=>({...h,rank:i+1,mark:useFinal?(h.raw.final_mark||''):(marks[i]||'')}))
  }, [features,weights,view,hasFinal])

  if (loading) return <Loading />
  if (!features.length) return <Empty>出走馬データがありません</Empty>

  if (selectedHorse) {
    const horse = ranked.find(h => h.horse_name === selectedHorse)
    if (horse) return <HorseDetail horse={horse} weights={weights} onBack={() => setSelectedHorse(null)} weightCategories={WEIGHT_GROUPS} />
  }

  const ok = (x: any) => x !== undefined && x !== null && x !== '' && x !== 'nan'
  const tcColor: Record<string, string> = { '良': 'bg-emerald-50 text-emerald-700 ring-emerald-200', '稍重': 'bg-amber-50 text-amber-700 ring-amber-200', '重': 'bg-orange-50 text-orange-700 ring-orange-200', '不良': 'bg-rose-50 text-rose-700 ring-rose-200' }
  const tc = weather?.predicted_track_condition
  const maxProb = ranked[0]?.prob || 1
  const presetKey = Object.entries(PRESETS).find(([, p]) => WEIGHT_GROUPS.every(g => (p[g.key] ?? 1) === (weights[g.key] ?? 1)))?.[0]
  const top3 = ranked.slice(0, 3)

  return (
    <div className="space-y-4">
      {/* ── AI 上位3頭 ── */}
      <div className="flex sm:grid sm:grid-cols-3 gap-3 overflow-x-auto no-scrollbar snap-x snap-mandatory -mx-3 px-3 sm:mx-0 sm:px-0">
        {top3.map((h, i) => (
          <button key={h.horse_name} onClick={() => setSelectedHorse(h.horse_name)}
            className={`text-left p-4 card-hover shrink-0 w-[78%] sm:w-auto snap-start ${i === 0 ? 'card-dark' : 'card'}`}>
            <div className="flex items-center justify-between">
              <span className={`eyebrow ${i === 0 ? '!text-gold-300' : ''}`}>{view === 'final' && hasFinal ? '最終見立て' : 'データモデル'} {i + 1}位</span>
              <Mark m={h.mark} className="text-2xl" />
            </div>
            <div className="mt-2 flex items-center gap-2.5">
              <Waku p={h.post_position} g={h.gate_number} />
              <div className="min-w-0">
                <div className={`font-extrabold text-base truncate ${i === 0 ? 'text-white' : 'text-slate-900'}`}>{h.horse_name}</div>
                <div className={`text-[11px] truncate ${i === 0 ? 'text-white/60' : 'text-slate-500'}`}>{h.jockey} · {h.sex}{h.age} · {h.running_style_label}</div>
              </div>
            </div>
            <div className="mt-3 flex items-end justify-between">
              <div>
                <div className={`text-[10px] ${i === 0 ? 'text-white/50' : 'text-slate-400'}`}>{view === 'final' && hasFinal ? '勝率（最終見立て）' : '勝率（データ）'}</div>
                <div className={`text-2xl font-black font-mono leading-none ${i === 0 ? 'text-gold-400' : 'text-brand-700'}`}>{(h.prob * 100).toFixed(1)}<span className="text-sm">%</span></div>
              </div>
              {h.raw.win_odds > 0 && (
                <div className={`text-right text-xs font-mono ${i === 0 ? 'text-white/70' : 'text-slate-500'}`}>
                  {h.raw.win_odds}倍<div className="text-[10px]">{h.raw.popularity}番人気</div>
                </div>
              )}
            </div>
          </button>
        ))}
      </div>

      {/* ── ツールバー ── */}
      <div className="card p-3 sm:p-4">
        <div className="flex flex-wrap items-center gap-2">
          {tc && <span className={`text-[11px] font-bold px-2 py-1 rounded-lg ring-1 ring-inset ${tcColor[tc] || 'bg-slate-50 text-slate-600 ring-slate-200'}`}>馬場 {tc}</span>}
          {ok(weather?.temperature_low) && <span className="text-[11px] text-slate-500 font-mono">{weather.temperature_low}〜{weather.temperature_high}℃</span>}
          {ok(weather?.forecast) && <span className="text-[11px] text-slate-500 truncate max-w-[16rem]" title={weather.forecast}>{String(weather.forecast).slice(0, 24)}</span>}
          <span className="flex-1" />
          {hasFinal && (
            <div className="seg">
              <button onClick={() => setView('final')} className={`seg-item ${view === 'final' ? 'seg-active' : ''}`}>最終見立て</button>
              <button onClick={() => setView('data')} className={`seg-item ${view === 'data' ? 'seg-active' : ''}`}>データモデル</button>
            </div>
          )}
          {view === 'data' && <>
          <span className="eyebrow mr-1 hidden sm:inline">重み付け</span>
          <div className="seg overflow-x-auto no-scrollbar max-w-full">
            {[['standard', '標準'], ['insight', '内容重視'], ['data', 'データ'], ['pedigree', '血統'], ['jockey', '騎手'], ['course', 'コース'], ['upset', '穴馬']].map(([k, l]) => (
              <button key={k} onClick={() => setWeights(PRESETS[k])} className={`seg-item ${presetKey === k ? 'seg-active' : ''}`}>{l}</button>
            ))}
          </div>
          <button onClick={() => setShowWeights(!showWeights)} className={showWeights ? 'btn btn-dark' : 'btn btn-ghost'}>
            <svg viewBox="0 0 24 24" className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth={2}><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" /></svg>
            詳細
          </button>
          </>}
        </div>
        <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
          {view === 'final' && hasFinal
            ? '最終見立て = 数値データに加えて、レース内容・追切・予想家・当日の馬場まで踏まえた総合レビューの勝率。印・シミュレーション・買い目はすべてこの値が基準です。右の小さい数字は数値データだけのモデルの順位。'
            : 'データモデル = 着順・上がり・血統・騎手などの数値だけで計算した参考値。下の「詳細」で項目ごとの重みを変えられます。'}
        </p>
        {view === 'data' && showWeights && (
          <div className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-x-5 gap-y-2 animate-fade-up">
            {WEIGHT_CATEGORIES.map(c => {
              const w = weights[c.key] ?? 1
              return (
                <label key={c.key} className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-500 w-10 shrink-0">{c.label}</span>
                  <input type="range" min="0" max="2" step="0.1" value={w} onChange={e => setWeights({ ...weights, [c.key]: parseFloat(e.target.value) })} className="flex-1 h-1.5" />
                  <span className={`text-[11px] font-mono w-7 text-right ${w !== 1 ? 'text-brand-700 font-bold' : 'text-slate-300'}`}>{w.toFixed(1)}</span>
                </label>
              )
            })}
          </div>
        )}
      </div>

      {/* ── 全馬ランキング ── */}
      <div className="card overflow-hidden divide-y divide-slate-100">
        {ranked.map(h => {
          const isExp = expanded === h.horse_name
          return (
            <div key={h.horse_name} className={`${isExp ? 'bg-slate-50/60' : ''}`}>
              <div className="flex items-center gap-3 px-3 sm:px-4 py-3 cursor-pointer hover:bg-slate-50/80 transition-colors" onClick={() => setExpanded(isExp ? null : h.horse_name)}>
                <div className={`w-4 sm:w-6 text-center font-black font-mono text-sm ${h.rank <= 3 ? 'text-slate-900' : 'text-slate-300'}`}>{h.rank}</div>
                <Waku p={h.post_position} g={h.gate_number} />
                <Mark m={h.mark} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <button onClick={e => { e.stopPropagation(); setSelectedHorse(h.horse_name) }} className="font-bold text-[15px] text-slate-900 hover:text-brand-700 truncate">{h.horse_name}</button>
                    <span className="text-[11px] text-slate-400">{h.sex}{h.age}</span>
                    {h.running_style_label && <span className="text-[10px] font-semibold text-slate-500 bg-slate-100 px-1.5 py-px rounded">{h.running_style_label}</span>}
                    {h.raw.review_grade && <span className="text-[10px] font-extrabold text-brand-700 bg-brand-50 px-1.5 py-px rounded">評価 {h.raw.review_grade}</span>}
                  </div>
                  <div className="text-[11px] text-slate-500 truncate mt-0.5">
                    {h.jockey}
                    {ok(h.sire) && <span className="text-slate-400"> · {h.sire}{ok(h.dam_sire) ? ` × ${h.dam_sire}` : ''}</span>}
                    {ok(h.trainer) && <span className="text-slate-400"> · {h.trainer}</span>}
                  </div>
                  {h.recent_5?.length > 0 && (
                    <div className="flex items-center gap-1 mt-1.5 overflow-x-auto no-scrollbar">
                      {h.recent_5.map((r, i) => (
                        <div key={i} title={`${r.date} ${r.race} ${r.finish}着`} className="flex items-center gap-1 shrink-0 pr-1.5">
                          <Fin v={r.finish} size="sm" />
                          <span className="text-[10px] text-slate-400 hidden sm:inline">{r.race}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <div className="w-[4.5rem] sm:w-36 shrink-0 text-right">
                  <div className="font-black font-mono text-[15px] text-slate-900">{(h.prob * 100).toFixed(1)}<span className="text-[11px] text-slate-400">%</span></div>
                  <Bar value={h.prob / maxProb} className="h-1 mt-1" />
                  {h.raw.win_odds > 0 && (
                    <div className="text-[10px] text-slate-400 font-mono mt-1">{h.raw.win_odds}倍 · <span className={h.raw.popularity <= 3 ? 'text-rose-500 font-bold' : ''}>{h.raw.popularity}人気</span></div>
                  )}
                  {view === 'final' && hasFinal && <div className="text-[10px] text-slate-400 font-mono">データ{h.dataRank}位</div>}
                </div>
              </div>

              {isExp && (
                <div className="px-4 sm:px-14 pb-4 animate-fade-up">
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-x-5 gap-y-1.5">
                    {WEIGHT_GROUPS.map(g => {
                      const w = g.scores.reduce((s, sk) => s + (h.scores[sk] || 0), 0) * (weights[g.key] ?? 1)
                      return (
                        <div key={g.key} className="flex items-center gap-2 text-[11px]">
                          <span className="w-10 text-slate-500 shrink-0">{g.label}</span>
                          <Bar value={w / 40} className="h-1" color={w < 0 ? 'from-rose-400 to-rose-500' : 'from-brand-400 to-brand-600'} />
                          <span className="w-6 text-right font-mono text-slate-600">{w.toFixed(0)}</span>
                        </div>
                      )
                    })}
                  </div>
                  <div className="mt-3 flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">{ok(h.english_name) ? h.english_name : ''}</span>
                    <button onClick={() => setSelectedHorse(h.horse_name)} className="btn btn-primary">馬の詳細を見る →</button>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
