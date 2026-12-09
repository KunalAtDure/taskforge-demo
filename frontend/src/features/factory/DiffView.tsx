import { cn } from '@/lib/utils';

export function DiffView({ diff }: { diff: string }) {
  if (!diff.trim()) return <p className="p-6 text-center text-[13px] text-ink-faint">No changes yet.</p>;
  const lines = diff.split('\n');
  return (
    <div className="max-h-[640px] overflow-auto rounded-xl border border-line bg-white">
      {lines.map((line, i) => {
        if (line.startsWith('diff --git')) {
          const file = line.split(' b/')[1] ?? line;
          return (
            <div key={i} className="sticky left-0 border-y border-line bg-canvas px-3 py-1.5 font-mono text-[12px] font-semibold text-ink first:border-t-0">
              {file}
            </div>
          );
        }
        if (/^(index |--- |\+\+\+ |new file mode|deleted file mode)/.test(line)) return null;
        const cls = line.startsWith('+') ? 'bg-[#e9f8ee] text-[#14532d]' : line.startsWith('-') ? 'bg-[#fdeeee] text-[#7f1d1d]' : line.startsWith('@@') ? 'bg-brand-soft/60 text-brand' : 'text-ink-soft';
        return (
          <div key={i} className={cn('diff-line', cls)}>
            {line || ' '}
          </div>
        );
      })}
    </div>
  );
}
