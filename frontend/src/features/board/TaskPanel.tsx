import { ExternalLink, Save } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { ErrorNote, Spinner } from '@/components/ui/feedback';
import { Field, Input, Select, Textarea } from '@/components/ui/form';
import { Sheet } from '@/components/ui/sheet';
import { relative } from '@/lib/utils';
import { api } from '@/services/api';
import type { ActivityItem, Task } from '@/services/types';

export function TaskPanel({ number, project, onClose, onSaved }: { number: number | null; project?: string; onClose: () => void; onSaved: () => void }) {
  const [task, setTask] = useState<Task | null>(null);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [draft, setDraft] = useState<Partial<Task>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!number) return;
    setTask(null);
    setDraft({});
    setError(null);
    api.task(number, project).then((r) => { setTask(r.task); setActivity(r.activity); }).catch((e) => setError(e.message));
  }, [number, project]);

  const save = async () => {
    if (!number) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateTask(number, draft, project);
      setTask(updated);
      setDraft({});
      onSaved();
      const r = await api.task(number, project);
      setActivity(r.activity);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const value = <K extends keyof Task>(k: K) => (draft[k] ?? task?.[k]) as Task[K];
  const set = (patch: Partial<Task>) => setDraft((d) => ({ ...d, ...patch }));
  const dirty = Object.keys(draft).length > 0;

  return (
    <Sheet open={!!number} onOpenChange={(o) => !o && onClose()} title={task ? `#${task.number} ${task.title}` : `#${number}`} description="Stored as a GitHub issue. Edits update the issue.">
      {!task && !error && <div className="p-6"><Spinner /></div>}
      {error && <div className="p-6"><ErrorNote>{error}</ErrorNote></div>}
      {task && (
        <div className="space-y-5 p-6">
          <div className="flex flex-wrap gap-1.5">{task.labels.map((l) => <Badge key={l} tone={l.startsWith('factory') ? 'violet' : 'neutral'}>{l}</Badge>)}</div>
          <Field label="Title"><Input value={value('title')} onChange={(e) => set({ title: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Status">
              <Select value={value('status')} onChange={(e) => set({ status: e.target.value as Task['status'] })}>
                <option value="todo">To Do</option><option value="in-progress">In Progress</option><option value="completed">Completed</option>
              </Select>
            </Field>
            <Field label="Priority">
              <Select value={value('priority')} onChange={(e) => set({ priority: e.target.value as Task['priority'] })}>
                <option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option>
              </Select>
            </Field>
            <Field label="Owner"><Input value={value('owner')} onChange={(e) => set({ owner: e.target.value })} /></Field>
            <Field label="Due date"><Input type="date" value={value('due_date')} onChange={(e) => set({ due_date: e.target.value })} /></Field>
          </div>
          <Field label="Description"><Textarea value={value('description')} onChange={(e) => set({ description: e.target.value })} /></Field>
          <Field label="Acceptance criteria" hint="One per line">
            <Textarea value={(value('acceptance_criteria') ?? []).join('\n')} onChange={(e) => set({ acceptance_criteria: e.target.value.split('\n').filter((l) => l.trim()) })} />
          </Field>
          <div className="flex items-center gap-2">
            <Button onClick={save} disabled={!dirty || saving}>{saving ? <Spinner className="text-white" /> : <Save size={15} />} Save to GitHub</Button>
            <a href={task.url} target="_blank" rel="noreferrer"><Button variant="secondary" type="button"><ExternalLink size={15} /> Open GitHub issue</Button></a>
          </div>
          <div>
            <h4 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Activity history</h4>
            {activity.length === 0 ? <p className="text-[13px] text-ink-faint">No activity yet.</p> : (
              <ol className="relative space-y-3 border-l border-line pl-4">
                {[...activity].reverse().map((a, i) => (
                  <li key={i} className="text-[13px]">
                    <span className="absolute -left-[4.5px] mt-1.5 h-2 w-2 rounded-full bg-line-strong" />
                    <span className="font-medium">{a.actor || 'someone'}</span> <span className="text-ink-soft">{a.text}</span>
                    <div className="text-[11.5px] text-ink-faint">{relative(a.ts)}</div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      )}
    </Sheet>
  );
}
