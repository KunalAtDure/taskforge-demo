import type { HTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

export type Tone = 'neutral' | 'blue' | 'teal' | 'violet' | 'amber' | 'red' | 'green';

const tones: Record<Tone, string> = {
  neutral: 'bg-[#eef2f7] text-ink-soft',
  blue: 'bg-brand-soft text-brand',
  teal: 'bg-teal-soft text-teal',
  violet: 'bg-violet-soft text-violet',
  amber: 'bg-amber-soft text-amber',
  red: 'bg-danger-soft text-danger',
  green: 'bg-success-soft text-success',
};

export function Badge({ tone = 'neutral', className, ...props }: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return <span className={cn('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap', tones[tone], className)} {...props} />;
}
