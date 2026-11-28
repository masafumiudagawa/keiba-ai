import { useEffect, useMemo, useState } from 'react'
import { Fin as FinBadge, WAKU_BG, Bar } from '../ui'

const Fin = ({ v }: { v: number | string }) => <FinBadge v={v} size="sm" />

interface Props { horse: any; weights: Record<string, number>; onBack: () => void; weightCategories: { key: string; label: string; scores: string[] }[] }

const TABS = [
  { id: 'profile', label: 'プロフィール' },
  { id: 'results', label: '競走成績' },
  { id: 'pedigree', label: '血統' },
  { id: 'analysis', label: 'スコア内訳' },
]

const v = (x: any) => x && x !== 'nan' && x !== '' && x !== 'undefined' ? x : null

export default function HorseDetail({ horse: h, weights, onBack, weightCategories }: Props) {
  const [tab, setTab] = useState('profile')
  const [photoIds, setPhotoIds] = useState<string[]>([])
  const [selectedPhoto, setSelectedPhoto] = useState<number>(0)

  useEffect(() => {
    if (!h.netkeiba_id) return
    fetch(`/api/horses/${h.netkeiba_id}/photos`)
      .then(r => r.json())
      .then(d => { if (d.photos?.length) setPhotoIds(d.photos) })
      .catch(() => {})
  }, [h.netkeiba_id])

  const scoreItems = useMemo(() =>
    weightCategories.map(c => {
      const raw = (c.scores || [c.key]).reduce((s: number, sk: string) => s + (h.scores[sk] || 0), 0)
      return { ...c, raw, weighted: raw * (weights[c.key] ?? 1) }
    }).sort((a, b) => b.weighted - a.weighted)
  , [h, weights, weightCategories])

  const wakuColor = WAKU_BG[h.post_position as number] || 'bg-slate-400 text-white'

  return (
    <div>
      <button onClick={onBack} className="btn btn-ghost mb-4">← 予測一覧に戻る</button>

      {/* ═══ Header ═══ */}
      <div className="card overflow-hidden mb-4">
        <div className="card-dark !rounded-none !shadow-none text-white p-5 sm:p-6">
          <div className="flex items-center gap-4">
            {/* Horse Photo or Waku Badge */}
            {photoIds.length > 0 ? (
              <img
                src={`/api/horses/${h.netkeiba_id}/photo/${photoIds[0]}`}
                alt={h.horse_name}
                className="w-20 h-20 sm:w-24 sm:h-24 rounded-2xl object-cover shadow-lg bg-slate-700"
              />
            ) : (
              <div className={`w-20 h-20 sm:w-24 sm:h-24 rounded-2xl flex flex-col items-center justify-center shadow-lg ${wakuColor}`}>
                <div className="text-[10px] opacity-70">{h.post_position}枠</div>
                <div className="text-3xl sm:text-4xl font-black">{h.gate_number}</div>
                <div className="text-[9px] opacity-60">{v(h.coat_color) || ''}</div>
              </div>
            )}
            <div className="flex-1 min-w-0">
              <h2 className="text-2xl sm:text-3xl font-black tracking-tight truncate">{h.horse_name}</h2>
              <div className="text-white/55 text-sm">
                {v(h.english_name) && <span>{h.english_name}</span>}
              </div>
              <div className="text-white/55 text-xs mt-1">
                {h.sex}{h.age} | {v(h.coat_color) || '-'} | {h.running_style_label}
              </div>
            </div>
            <div className="text-right shrink-0">
              <div className="text-3xl sm:text-4xl font-black font-mono text-gold-400">{(h.prob * 100).toFixed(1)}<span className="text-lg">%</span></div>
              <div className="eyebrow !text-white/40 mt-1">{h.raw.final_win_prob != null ? '勝率（最終見立て）' : '勝率（データ）'}</div>
            </div>
          </div>
        </div>

        {/* Quick Stats */}
        <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 p-3 sm:p-4">
          {[
            ['オッズ', h.raw.win_odds ? `${h.raw.win_odds}倍` : '-', h.raw.popularity > 0 ? `${h.raw.popularity}人気` : ''],
            ['成績', h.career, `G1: ${h.raw.g1_wins || 0}勝`],
            ['能力値', h.raw.speed_figure || '-', ''],
            ['上がり3F', h.raw.best_last3f || '-', ''],
            ['調教', `${h.raw.training || 3}/5`, ''],
            ['賞金', v(h.total_prize) ? `${Number(h.total_prize).toLocaleString()}万` : '-', ''],
          ].map(([label, val, sub], i) => (
            <div key={i} className="stat">
              <div className="stat-label">{label}</div>
              <div className="stat-value truncate">{val}</div>
              {sub && <div className="text-[10px] text-slate-400">{sub}</div>}
            </div>
          ))}
        </div>
      </div>

      {/* ═══ Tabs ═══ */}
      <div className="seg mb-3 overflow-x-auto no-scrollbar max-w-full">
        {TABS.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className={`seg-item ${tab === t.id ? 'seg-active' : ''}`}>
            {t.label}
          </button>
        ))}
      </div>

      <div className="card overflow-hidden">

        {/* ── Profile ── */}
        {tab === 'profile' && (
          <div className="p-5">
            {/* 馬画像ギャラリー */}
            {photoIds.length > 0 && (
              <div className="mb-4">
                <div className="rounded-lg overflow-hidden bg-slate-100 mb-2">
                  <img
                    src={`/api/horses/${h.netkeiba_id}/photo/${photoIds[selectedPhoto]}`}
                    alt={`${h.horse_name} - ${selectedPhoto + 1}`}
                    className="w-full max-h-80 object-contain mx-auto"
                  />
                </div>
                {photoIds.length > 1 && (
                  <div className="flex gap-1.5 overflow-x-auto pb-1">
                    {photoIds.map((pid, i) => (
                      <button key={pid} onClick={() => setSelectedPhoto(i)}
                        className={`shrink-0 rounded overflow-hidden border-2 transition-colors ${
                          i === selectedPhoto ? 'border-blue-500' : 'border-transparent hover:border-slate-300'
                        }`}>
                        <img
                          src={`/api/horses/${h.netkeiba_id}/photo/${pid}`}
                          alt={`${h.horse_name} - ${i + 1}`}
                          className="w-16 h-12 object-cover"
                          loading="lazy"
                        />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* 基本情報を明確なラベル付きで */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <h3 className="eyebrow mb-2 pb-1.5 border-b border-slate-100">基本情報</h3>
                <dl className="space-y-1.5 text-sm">
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">馬名</dt><dd className="font-bold">{h.horse_name}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">性齢</dt><dd>{h.sex}{h.age}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">毛色</dt><dd>{v(h.coat_color) || '-'}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">脚質</dt><dd>{h.running_style_label}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">馬体重</dt><dd>{v(h.weight) ? h.weight + 'kg' : '-'}</dd></div>
                </dl>
              </div>
              <div>
                <h3 className="eyebrow mb-2 pb-1.5 border-b border-slate-100">関係者</h3>
                <dl className="space-y-1.5 text-sm">
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">騎手</dt><dd className="font-medium">{h.jockey}{h.raw.jockey_g1 > 0 && <span className="text-xs text-slate-400 ml-1">(G1: {h.raw.jockey_g1}勝)</span>}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">調教師</dt><dd>{v(h.trainer) || '-'}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">馬主</dt><dd>{v(h.owner) || '-'}</dd></div>
                  <div className="flex"><dt className="text-slate-400 w-20 shrink-0">獲得賞金</dt><dd>{v(h.total_prize) ? Number(h.total_prize).toLocaleString() + '万円' : '-'}</dd></div>
                </dl>
              </div>
            </div>

            {/* 血統（プロフィール内にも簡易表示） */}
            <div className="mt-4 pt-3 border-t border-slate-100">
              <h3 className="eyebrow mb-2">血統</h3>
              <div className="flex gap-6 text-sm">
                <div><span className="text-slate-400 text-xs">父: </span><span className="font-bold">{v(h.sire) || '-'}</span></div>
                <div><span className="text-slate-400 text-xs">母の父: </span><span className="font-bold">{v(h.dam_sire) || '-'}</span></div>
              </div>
            </div>

            {/* 世論 */}
            <div className="mt-4 pt-3 border-t border-slate-100">
              <h3 className="eyebrow mb-2">世論・調教評価</h3>
              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="stat">
                  <div className="stat-label">YouTube</div>
                  <div className="font-black text-brand-700 text-xl font-mono">{h.raw.yt_score || 0}</div>
                </div>
                <div className="stat">
                  <div className="stat-label">ニュース</div>
                  <div className="font-black text-brand-700 text-xl font-mono">{h.raw.news_score || 0}</div>
                </div>
                <div className="stat">
                  <div className="stat-label">追い切り</div>
                  <div className="font-black text-brand-700 text-xl font-mono">{h.raw.training || 3}<span className="text-xs font-normal">/5</span></div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ── Results ── */}
        {tab === 'results' && (
          <div className="overflow-x-auto">
            <table className="tbl min-w-[520px]">
              <thead>
                <tr>
                  <th className="px-2 py-2 text-left">日付</th>
                  <th className="px-2 py-2 text-left">開催</th>
                  <th className="px-2 py-2 text-left">レース</th>
                  <th className="px-2 py-2 text-right">距離</th>
                  <th className="px-2 py-2 text-center">着順</th>
                  <th className="px-2 py-2 text-right">タイム</th>
                  <th className="px-2 py-2 text-right">上がり</th>
                  <th className="px-2 py-2 text-left">通過</th>
                </tr>
              </thead>
              <tbody>
                {h.recent_5?.map((r: any, i: number) => (
                  <tr key={i} >
                    <td className="px-2 py-2 text-slate-500">{r.date}</td>
                    <td className="px-2 py-2">{r.venue}</td>
                    <td className="px-2 py-2 font-medium">{r.race} {r.grade && <span className="text-red-500 text-[10px] ml-0.5">{r.grade}</span>}</td>
                    <td className="px-2 py-2 text-right font-mono">{r.dist}m</td>
                    <td className="px-2 py-2 text-center"><Fin v={r.finish} /></td>
                    <td className="px-2 py-2 text-right font-mono text-slate-500">{v(r.time) || '-'}</td>
                    <td className="px-2 py-2 text-right font-mono text-brand-700 font-bold">{v(r.last3f) || '-'}</td>
                    <td className="px-2 py-2 text-slate-400">{v(r.passing) || '-'}</td>
                  </tr>
                ))}
                {(!h.recent_5 || h.recent_5.length === 0) && (
                  <tr><td colSpan={8} className="px-2 py-8 text-center text-slate-400">競走成績データなし</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* ── Pedigree ── */}
        {tab === 'pedigree' && (
          <div className="p-5">
            <div className="max-w-md mx-auto">
              {/* 3代血統表 */}
              <div className="border border-slate-200 rounded-lg overflow-hidden text-sm">
                {/* 父系 */}
                <div className="flex border-b border-slate-200">
                  <div className="bg-brand-50 border-r border-slate-200 p-3 w-32 sm:w-40 flex flex-col items-center justify-center">
                    <div className="stat-label">父</div>
                    <div className="font-bold text-brand-800 text-center">{v(h.sire) || '-'}</div>
                  </div>
                  <div className="flex-1 flex flex-col text-xs">
                    <div className="border-b border-slate-100 p-2 px-3 text-slate-400 bg-slate-50">
                      <span className="text-[9px] text-slate-300">父の父</span>
                    </div>
                    <div className="p-2 px-3 text-slate-400 bg-slate-50">
                      <span className="text-[9px] text-slate-300">父の母</span>
                    </div>
                  </div>
                </div>
                {/* 母系 */}
                <div className="flex">
                  <div className="bg-pink-50 border-r border-slate-200 p-3 w-32 sm:w-40 flex flex-col items-center justify-center">
                    <div className="text-[10px] text-pink-400">母</div>
                    <div className="font-bold text-pink-800 text-center">-</div>
                  </div>
                  <div className="flex-1 flex flex-col text-xs">
                    <div className="border-b border-slate-100 p-2 px-3 bg-slate-50">
                      <span className="text-[9px] text-slate-300">母の父（BMS）</span>
                      <div className="font-medium text-slate-700">{v(h.dam_sire) || '-'}</div>
                    </div>
                    <div className="p-2 px-3 text-slate-400 bg-slate-50">
                      <span className="text-[9px] text-slate-300">母の母</span>
                    </div>
                  </div>
                </div>
              </div>
              <div className="mt-3 text-center text-[10px] text-slate-400">※ 父・母の父のみ表示（3代以降は未取得）</div>
            </div>
          </div>
        )}

        {/* ── AI Analysis ── */}
        {tab === 'analysis' && (
          <div className="p-5">
            <div className="text-xs text-slate-400 mb-3">データモデルのスコア内訳（ウェイト適用後 / 大きい順）。最終見立てはこれにレース内容・追切・予想家・馬場の判断を加えたもの</div>
            <div className="space-y-2">
              {scoreItems.map(s => (
                <div key={s.key} className="flex items-center gap-2">
                  <span className="w-14 text-slate-500 text-xs shrink-0">{s.label}</span>
                  <Bar value={s.weighted / 40} className="h-2.5" />
                  <span className="w-10 text-right font-mono text-xs font-bold text-slate-700">{s.weighted.toFixed(0)}</span>
                  {(weights[s.key] ?? 1) !== 1 && <span className="text-[10px] text-brand-600 w-8">×{(weights[s.key] ?? 1).toFixed(1)}</span>}
                </div>
              ))}
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex justify-between items-center">
              <span className="text-slate-400 text-xs">合計スコア</span>
              <span className="font-mono font-black text-2xl text-brand-800">{h.total.toFixed(0)}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
