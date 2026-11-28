// 画面共通の小さな表示部品
import type { ReactNode } from 'react'

export const WAKU_BG: Record<number, string> = {
  1: 'bg-white text-slate-900 ring-1 ring-inset ring-slate-300',
  2: 'bg-slate-900 text-white',
  3: 'bg-red-600 text-white',
  4: 'bg-blue-600 text-white',
  5: 'bg-yellow-400 text-slate-900',
  6: 'bg-emerald-600 text-white',
  7: 'bg-orange-500 text-white',
  8: 'bg-pink-500 text-white',
}

export const MARK_COLOR: Record<string, string> = {
  '◎': 'text-rose-600', '○': 'text-brand-600', '〇': 'text-brand-600', '▲': 'text-amber-500',
  '☆': 'text-violet-500', '△': 'text-slate-500', '注': 'text-emerald-600',
}

/** 枠番 + 馬番 */
export function Waku({ p, g, size = 'md' }: { p: number; g: number; size?: 'sm' | 'md' | 'lg' }) {
  const s = size === 'lg' ? 'w-11 h-12 text-lg' : size === 'sm' ? 'w-6 h-7 text-[11px]' : 'w-8 h-9 text-sm'
  return (
    <div className={`${s} rounded-lg flex flex-col items-center justify-center font-black leading-none shrink-0 ${WAKU_BG[p] || 'bg-slate-200 text-slate-600'}`}>
      {size !== 'sm' && <span className="text-[8px] font-bold opacity-60 mb-0.5">{p}枠</span>}
      <span className="font-mono">{g || '-'}</span>
    </div>
  )
}

/** 着順の丸 */
export function Fin({ v, size = 'md' }: { v?: number | string | null; size?: 'sm' | 'md' }) {
  const n = typeof v === 'number' ? v : parseInt(String(v ?? ''))
  const s = size === 'sm' ? 'w-5 h-5 text-[10px]' : 'w-7 h-7 text-xs'
  const bg = n === 1 ? 'bg-gradient-to-br from-gold-400 to-gold-600 text-ink-950'
    : n === 2 ? 'bg-slate-400 text-white'
    : n === 3 ? 'bg-amber-700 text-white'
    : n ? 'bg-white text-slate-600 ring-1 ring-inset ring-slate-200' : 'bg-slate-100 text-slate-300'
  return <span className={`${s} rounded-full ${bg} font-bold font-mono inline-flex items-center justify-center shrink-0`}>{n || '-'}</span>
}

export function Mark({ m, className = 'text-xl' }: { m?: string; className?: string }) {
  if (!m) return <span className={`${className} w-5`} />
  return <span className={`${className} font-black leading-none ${MARK_COLOR[m] || 'text-slate-400'}`}>{m}</span>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="card py-16 text-center text-sm text-slate-400">{children}</div>
}

export function Loading() {
  return (
    <div className="space-y-2">
      {[0, 1, 2, 3].map(i => <div key={i} className="card h-20 animate-pulse bg-slate-50" />)}
    </div>
  )
}

export function PageHeader({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
      <div>
        <h2 className="text-lg font-extrabold tracking-tight text-slate-900">{title}</h2>
        {sub && <p className="text-xs text-slate-500 mt-0.5">{sub}</p>}
      </div>
      {right}
    </div>
  )
}

/** 0〜1 の割合バー */
export function Bar({ value, className = 'h-1.5', color = 'from-brand-500 to-brand-700' }: { value: number; className?: string; color?: string }) {
  return (
    <div className={`w-full rounded-full bg-slate-100 overflow-hidden ${className}`}>
      <div className={`h-full rounded-full bg-gradient-to-r ${color}`} style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
    </div>
  )
}
