import { useEffect, useState, useMemo } from 'react'
import HorseDetail from './HorseDetail'

const MARK_COLORS: Record<string, string> = { '◎': 'text-red-600', '○': 'text-blue-600', '▲': 'text-amber-600', '△': 'text-slate-500' }
const WAKU_BG: Record<number, string> = { 1: 'bg-white border border-slate-300 text-slate-800', 2: 'bg-gray-900 text-white', 3: 'bg-red-600 text-white', 4: 'bg-blue-600 text-white', 5: 'bg-yellow-400 text-gray-900', 6: 'bg-green-600 text-white', 7: 'bg-orange-500 text-white', 8: 'bg-pink-500 text-white' }
const FIN_BG: Record<number, string> = { 1: 'bg-red-600 text-white', 2: 'bg-blue-600 text-white', 3: 'bg-green-600 text-white' }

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

const Fin = ({v}:{v:number|string}) => { const n = typeof v==='number'?v:parseInt(String(v)); if(!n||isNaN(n)) return <span className="w-5 h-5 rounded-full bg-slate-200 text-slate-400 text-[10px] inline-flex items-center justify-center">-</span>; return <span className={`w-5 h-5 rounded-full ${FIN_BG[n]||'bg-slate-300 text-slate-600'} text-[10px] font-bold inline-flex items-center justify-center`}>{n}</span> }
const Waku = ({p,g}:{p:number;g:number}) => p ? <div className={`w-7 h-8 rounded flex flex-col items-center justify-center text-[10px] font-bold leading-tight ${WAKU_BG[p]||'bg-slate-200'}`}><div className="text-[8px] opacity-70">{p}</div><div className="text-xs">{g}</div></div> : null

export default function PredictionTable({ raceId }: { raceId: string }) {
  const [features, setFeatures] = useState<Horse[]>([])
  const [config, setConfig] = useState<any>(null)
  const [weather, setWeather] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [weights, setWeights] = useState<Record<string, number>>(PRESETS.standard)
  const [showWeights, setShowWeights] = useState(false)
  const [expanded, setExpanded] = useState<string|null>(null)
  const [selectedHorse, setSelectedHorse] = useState<string|null>(null)

  useEffect(() => { setLoading(true); fetch(`/api/races/${raceId}/features`).then(r=>r.json()).then(d=>{setFeatures(d.features||[]);setConfig(d.config||{});setWeather(d.weather||null)}).catch(()=>{}).finally(()=>setLoading(false)) }, [raceId])

  const ranked = useMemo(() => {
    if(!features.length) return []
    const scored = features.map(h=>{const total=Object.entries(h.scores).reduce((s,[k,v])=>s+v*(weights[SCORE_TO_GROUP[k]||k]??1),0);return{...h,total}})
    const mn=Math.min(...scored.map(s=>s.total)),mx=Math.max(...scored.map(s=>s.total)),rng=mx-mn
    const wp=rng>0?scored.map(s=>({...s,prob:(s.total-mn)/rng})):scored.map(s=>({...s,prob:1/scored.length}))
    const ps=wp.reduce((s,h)=>s+h.prob,0)||1
    const f=wp.map(s=>({...s,prob:s.prob/ps})).sort((a,b)=>b.prob-a.prob)
    const marks=['◎','○','▲','△','△']
    return f.map((h,i)=>({...h,rank:i+1,mark:marks[i]||''}))
  }, [features,weights])

  if(loading) return <div className="text-center py-20 text-slate-400">読み込み中...</div>
  if(!features.length) return <div className="text-center py-20 text-slate-400">出走馬データがありません</div>

  // 馬詳細画面
  if (selectedHorse) {
    const horse = ranked.find(h => h.horse_name === selectedHorse)
    if (horse) {
      return <HorseDetail horse={horse} weights={weights} onBack={() => setSelectedHorse(null)} weightCategories={WEIGHT_GROUPS} />
    }
  }

  const tc:Record<string,string>={'良':'text-emerald-600','稍重':'text-amber-600','重':'text-orange-600','不良':'text-red-600'}

  return (
    <div>
      {/* Race Info + Weather */}
      {(config||weather)&&<div className="bg-gradient-to-r from-blue-900 to-indigo-900 rounded-xl p-3 mb-3 text-white shadow">
        <div className="flex flex-wrap gap-x-3 gap-y-1 items-center text-xs sm:text-sm">
          {config?.grade&&<span className="bg-red-600 px-2 py-0.5 rounded-full text-xs font-bold">{config.grade}</span>}
          <span className="font-bold">{config?.name}</span>
          <span className="text-blue-200">{config?.venue} {config?.surface}{config?.distance}m</span>
          {config?.date&&<span className="text-blue-200">{config.date}</span>}
          {config?.post_time&&<span className="text-blue-200">{config.post_time}発走</span>}
        </div>
        {weather?.forecast&&<div className="flex flex-wrap gap-x-3 gap-y-1 mt-1 text-xs text-blue-100">
          <span>天気:<strong className="text-white ml-0.5">{weather.forecast}</strong></span>
          {weather.temperature_low!=null&&<span>{weather.temperature_low}〜{weather.temperature_high}℃</span>}
          {weather.precipitation_mm!=null&&<span>降水:{weather.precipitation_mm}mm</span>}
          {weather.predicted_track_condition&&<span>馬場:<strong className={`${tc[weather.predicted_track_condition]||''} bg-white/20 px-1 rounded`}>{weather.predicted_track_condition}</strong></span>}
        </div>}
      </div>}

      {/* Weight */}
      <div className="mb-3">
        <button onClick={()=>setShowWeights(!showWeights)} className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${showWeights?'bg-blue-700 text-white border-blue-700':'bg-white text-slate-600 border-slate-200'}`}>⚙ ウェイト {showWeights?'▲':'▼'}</button>
      </div>
      {showWeights&&<div className="bg-white rounded-xl border border-slate-200 p-3 mb-3 shadow-sm">
        <div className="flex flex-wrap gap-1.5 mb-2 pb-2 border-b border-slate-100">
          {[['standard','標準'],['insight','内容重視'],['data','データ重視'],['pedigree','血統重視'],['jockey','騎手重視'],['course','コース重視'],['upset','穴馬発掘']].map(([k,l])=>(<button key={k} onClick={()=>setWeights(PRESETS[k])} className="px-2 py-1 rounded text-xs bg-slate-50 border border-slate-200 hover:bg-blue-50">{l}</button>))}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-1.5">
          {WEIGHT_CATEGORIES.map(c=>(<div key={c.key} className="flex items-center gap-1"><span className="text-[10px] text-slate-500 w-8 shrink-0">{c.label}</span><input type="range" min="0" max="2" step="0.1" value={weights[c.key]??1} onChange={e=>setWeights({...weights,[c.key]:parseFloat(e.target.value)})} className="flex-1 h-2 accent-blue-600"/><span className={`text-[10px] font-mono w-6 text-right ${(weights[c.key]??1)!==1?'text-blue-700 font-bold':'text-slate-400'}`}>{(weights[c.key]??1).toFixed(1)}</span></div>))}
        </div>
      </div>}

      {/* ═══ Horse Cards (All Breakpoints) ═══ */}
      <div className="space-y-1.5">
        {ranked.map(h=>{
          const isExp = expanded===h.horse_name
          return (
          <div key={h.horse_name} className={`bg-white rounded-lg shadow-sm border overflow-hidden ${h.rank<=3?'border-l-4 border-l-blue-500 border-slate-200':'border-slate-200'}`}>
            {/* Main Row */}
            <div className="flex items-stretch cursor-pointer" onClick={()=>setExpanded(isExp?null:h.horse_name)}>
              {/* Waku + Mark */}
              <div className="flex items-center gap-1.5 px-2 py-2 shrink-0">
                <Waku p={h.post_position} g={h.gate_number}/>
                <span className={`text-xl leading-none ${MARK_COLORS[h.mark]||''}`}>{h.mark}</span>
              </div>

              {/* Horse Info */}
              <div className="flex-1 min-w-0 py-1.5 pr-2">
                {/* Line 1: 馬名 + 属性 */}
                <div className="flex items-baseline gap-1 flex-wrap">
                  <button onClick={e=>{e.stopPropagation();setSelectedHorse(h.horse_name)}}
                    className={`font-bold text-sm hover:underline ${h.rank===1?'text-red-600':h.rank<=3?'text-blue-700':'text-slate-800'}`}>{h.horse_name}</button>
                  <span className="text-[10px] text-slate-400">{h.sex}{h.age}</span>
                  {h.coat_color&&h.coat_color!=='nan'&&<span className="text-[10px] text-slate-400">{h.coat_color}</span>}
                  <span className="text-[10px] bg-slate-100 text-slate-500 px-1 rounded">{h.running_style_label}</span>
                  <button onClick={e=>{e.stopPropagation();setSelectedHorse(h.horse_name)}}
                    className="text-[10px] bg-blue-50 text-blue-600 hover:bg-blue-100 px-1.5 py-0.5 rounded border border-blue-200">詳細→</button>
                </div>
                {/* Line 2: 騎手 + 血統 */}
                <div className="text-[10px] text-slate-500 leading-snug mt-0.5">
                  <span className="text-slate-400">騎手:</span><span className="font-medium ml-0.5">{h.jockey}</span>
                  <span className="mx-1 text-slate-300">|</span>
                  <span className="text-slate-400">血統:</span><span className="ml-0.5">{h.sire&&h.sire!=='nan'?h.sire:'-'}{h.dam_sire&&h.dam_sire!=='nan'&&h.dam_sire!==''?` × ${h.dam_sire}`:''}</span>
                </div>
                {/* Line 3: 調教師 + 馬体重 + 戦績 + 馬主 + 賞金 */}
                <div className="text-[10px] text-slate-500 leading-snug">
                  {h.trainer&&h.trainer!=='nan'&&<><span className="text-slate-400">厩舎:</span><span className="ml-0.5">{h.trainer}</span><span className="mx-1 text-slate-300">|</span></>}
                  {h.weight&&h.weight!=='nan'&&<><span className="text-slate-400">体重:</span><span className="ml-0.5">{h.weight}kg</span><span className="mx-1 text-slate-300">|</span></>}
                  <span className="text-slate-400">成績:</span><span className="ml-0.5">{h.career}</span>
                  {h.owner&&h.owner!=='nan'&&<><span className="mx-1 text-slate-300">|</span><span className="text-slate-400">馬主:</span><span className="ml-0.5">{h.owner}</span></>}
                  {h.total_prize&&h.total_prize!=='nan'&&h.total_prize!==''&&<><span className="mx-1 text-slate-300">|</span><span className="text-slate-400">賞金:</span><span className="ml-0.5">{Number(h.total_prize).toLocaleString()}万</span></>}
                </div>
              </div>

              {/* Odds + AI */}
              <div className="flex flex-col items-end justify-center px-2 shrink-0 border-l border-slate-100">
                {h.raw.win_odds>0&&<div className="font-mono font-bold text-sm">{h.raw.win_odds}倍</div>}
                {h.raw.popularity>0&&<span className={`text-[10px] px-1.5 rounded-full font-bold ${h.raw.popularity<=3?'bg-red-100 text-red-700':'bg-slate-100 text-slate-500'}`}>{h.raw.popularity}人気</span>}
                <div className="font-mono font-bold text-sm text-blue-700 mt-0.5">{(h.prob*100).toFixed(1)}%</div>
              </div>
            </div>

            {/* Recent 5 (always visible) */}
            {h.recent_5?.length>0&&<div className="px-3 pb-2 border-t border-slate-50">
              <div className="flex gap-1.5 overflow-x-auto py-1">
                {h.recent_5.map((r,i)=>(
                  <div key={i} className="flex flex-col items-center shrink-0 min-w-[44px]">
                    <Fin v={r.finish}/>
                    <span className="text-[8px] text-slate-400 leading-tight mt-0.5">{r.race}</span>
                    {r.time&&r.time!=='nan'&&r.time!==''&&<span className="text-[8px] text-slate-400 font-mono">{r.time}</span>}
                    {r.last3f&&r.last3f!=='nan'&&r.last3f!==''&&<span className="text-[8px] text-blue-500 font-mono">{r.last3f}</span>}
                    {r.passing&&r.passing!=='nan'&&r.passing!==''&&<span className="text-[7px] text-slate-300">{r.passing}</span>}
                  </div>
                ))}
              </div>
            </div>}

            {/* Probability Bar */}
            <div className="px-3 pb-1.5">
              <div className="bg-slate-200 rounded-full h-1.5">
                <div className="bg-blue-600 h-1.5 rounded-full" style={{width:`${h.prob*100}%`}}/>
              </div>
            </div>

            {/* Expanded: Score Breakdown */}
            {isExp&&<div className="bg-slate-50 px-3 py-2 border-t border-slate-100">
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-1">
                {WEIGHT_GROUPS.map(g=>{
                  const groupW = weights[g.key]??1
                  const raw = g.scores.reduce((s,sk)=>s+(h.scores[sk]||0),0)
                  const w = raw * groupW
                  return(
                  <div key={g.key} className="flex items-center gap-1 text-[10px]">
                    <span className="w-8 text-slate-400 shrink-0">{g.label}</span>
                    <div className="flex-1 bg-slate-200 rounded-full h-1"><div className="bg-blue-500 h-1 rounded-full" style={{width:`${Math.min(w/2,100)}%`}}/></div>
                    <span className="w-5 text-right font-mono text-slate-600">{w.toFixed(0)}</span>
                  </div>
                )})}
              </div>
              {h.english_name&&h.english_name!=='nan'&&<div className="text-[10px] text-slate-400 mt-1">{h.english_name}</div>}
            </div>}
          </div>
        )})}
      </div>
    </div>
  )
}
