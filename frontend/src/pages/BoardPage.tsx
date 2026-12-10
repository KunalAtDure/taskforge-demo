import { CalendarDays, Factory, Plus, Search, SquareKanban, User } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { EmptyState, ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { Field, Input, Select, Textarea } from '@/components/ui/form';
import { Modal } from '@/components/ui/sheet';
import { TaskPanel } from '@/features/board/TaskPanel';
import { ProjectSwitcher } from '@/features/projects/ProjectSwitcher';
import { useSelectedProject } from '@/hooks/useProject';
import { useApi } from '@/hooks/useApi';
import { cn } from '@/lib/utils';
import { api } from '@/services/api';
import type { BoardStatus, Priority, Task } from '@/services/types';

const COLUMNS: { id: BoardStatus; label: string; dot: string }[] = [
  { id: 'todo', label: 'To Do', dot: 'bg-brand' },
  { id: 'in-progress', label: 'In Progress', dot: 'bg-amber' },
  { id: 'completed', label: 'Completed', dot: 'bg-teal' },
];
const PRIORITY_TONE = { high: 'red', medium: 'amber', low: 'teal' } as const;

function TaskCard({ task, onOpen }: { task: Task; onOpen: () => void }) {
  return (
    <button onClick={onOpen} className="w-full rounded-xl border border-line bg-white p-3.5 text-left shadow-[var(--shadow-card)] transition hover:shadow-[var(--shadow-lift)]">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[11.5px] text-ink-faint">#{task.number}</span>
        <Badge tone={PRIORITY_TONE[task.priority]}>{task.priority}</Badge>
      </div>
      <div className="mt-1.5 text-[13.5px] font-medium leading-snug text-ink">{task.title}</div>
      <div className="mt-2 flex flex-wrap gap-1">
        {task.labels.filter((l) => l.startsWith('factory:')).map((l) => <Badge key={l} tone="violet"><Factory size={10} />{l.replace('factory:', '')}</Badge>)}
      </div>
      <div className="mt-2.5 flex items-center justify-between text-[11.5px] text-ink-soft">
        <span className="inline-flex items-center gap-1"><User size={11} />{task.owner || 'Unassigned'}</span>
        {task.due_date && <span className={cn('inline-flex items-center gap-1', task.overdue && 'font-medium text-danger')}><CalendarDays size={11} />{task.due_date}</span>}
      </div>
    </button>
  );
}

export function BoardPage() {
  const [project, selectProject] = useSelectedProject();
  const { data: projectsData } = useApi(api.projects, []);
  const projects = projectsData?.projects ?? [];
  const current = projects.find((p) => p.id === project);
  const { data, error, loading, reload, setData } = useApi(() => api.board(project), [project]);
  // GitHub's issue list lags a few seconds behind a create: show the new task at once, then re-sync.
  const addCreated = (task: Task) => {
    setData((d) => (d ? { ...d, tasks: [task, ...d.tasks.filter((t) => t.number !== task.number)] } : d));
    setTimeout(reload, 4000);
  };
  const [query, setQuery] = useState('');
  const [priorities, setPriorities] = useState<Priority[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);

  const tasks = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.tasks ?? []).filter((t) => (!q || `${t.title} ${t.description} ${t.owner}`.toLowerCase().includes(q)) && (!priorities.length || priorities.includes(t.priority)));
  }, [data, query, priorities]);

  return (
    <div>
      <PageHeader
        title={projects.length > 1 ? `${current?.name ?? 'WorkBoard'} tasks` : 'WorkBoard'}
        description={data ? <>Business tasks from <span className="font-mono">{data.source.replace('github:', '')}</span>. GitHub issues are the source of truth.</> : 'Business tasks backed by GitHub issues.'}
        actions={<Button onClick={() => setCreating(true)} disabled={!data}><Plus size={16} /> New task</Button>}
      />
      {projects.length > 1 && (
        <div className="mb-5"><ProjectSwitcher projects={projects} selected={project} onSelect={(id) => { setOpen(null); selectProject(id); }} /></div>
      )}
      {error && <ErrorNote className="mb-5">{error}{error.includes('not configured') && <> <Link to="/settings" className="underline">Open Settings</Link></>}</ErrorNote>}
      {loading && !data && <Spinner />}
      {data && (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-faint" />
              <Input className="w-72 pl-9" placeholder="Search tasks" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search tasks" />
            </div>
            <div className="flex gap-1.5" role="group" aria-label="Priority filter">
              {(['high', 'medium', 'low'] as Priority[]).map((p) => (
                <button key={p} onClick={() => setPriorities((s) => (s.includes(p) ? s.filter((x) => x !== p) : [...s, p]))} className={cn('rounded-full border px-3 py-1 text-[12.5px] font-medium capitalize', priorities.includes(p) ? 'border-brand bg-brand-soft text-brand' : 'border-line bg-white text-ink-soft')} aria-pressed={priorities.includes(p)}>
                  {p}
                </button>
              ))}
            </div>
            <span className="text-[12.5px] text-ink-faint">{tasks.length} of {data.tasks.length} tasks · {data.metrics.completion_rate}% complete · {data.metrics.overdue} overdue</span>
          </div>
          {data.tasks.length === 0 ? (
            <EmptyState icon={<SquareKanban />} title="No tasks yet" action={<Link to="/github"><Button variant="secondary">Seed the demo issues</Button></Link>}>The repository has no issues. Seed the demonstration issues from the GitHub Integration page.</EmptyState>
          ) : (
            <div className="grid gap-4 lg:grid-cols-3">
              {COLUMNS.map((col) => {
                const items = tasks.filter((t) => t.status === col.id);
                return (
                  <section key={col.id} className="rounded-2xl bg-[#eef2f7] p-3" aria-label={col.label}>
                    <h2 className="mb-3 flex items-center justify-between px-1 text-[13.5px] font-semibold">
                      <span className="flex items-center gap-2"><span className={cn('h-2 w-2 rounded-full', col.dot)} />{col.label}</span>
                      <span className="rounded-full bg-white px-2 text-[12px] text-ink-soft">{items.length}</span>
                    </h2>
                    <div className="space-y-2.5">
                      {items.map((t) => <TaskCard key={t.number} task={t} onOpen={() => setOpen(t.number)} />)}
                      {items.length === 0 && <p className="py-6 text-center text-[12.5px] text-ink-faint">{query.trim() || priorities.length ? 'No tasks match your filters.' : 'No tasks here.'}</p>}
                    </div>
                  </section>
                );
              })}
            </div>
          )}
        </>
      )}
      <TaskPanel number={open} project={project} onClose={() => setOpen(null)} onSaved={reload} />
      <CreateTask project={project} open={creating} onOpenChange={setCreating} onCreated={(task) => { setCreating(false); addCreated(task); }} />
    </div>
  );
}

function CreateTask({ open, onOpenChange, onCreated, project }: { open: boolean; onOpenChange: (o: boolean) => void; onCreated: (task: Task) => void; project: string }) {
  const [form, setForm] = useState({ title: '', description: '', priority: 'medium' as Priority, owner: '', due_date: '', criteria: '' });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const submit = async () => {
    setSaving(true);
    setError(null);
    try {
      const task = await api.createTask({ title: form.title, description: form.description, priority: form.priority, owner: form.owner, due_date: form.due_date, acceptance_criteria: form.criteria.split('\n').filter((l) => l.trim()) }, project);
      setForm({ title: '', description: '', priority: 'medium', owner: '', due_date: '', criteria: '' });
      onCreated(task);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="New task (creates a GitHub issue)">
      <div className="space-y-3">
        <Field label="Title"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
        <Field label="Description"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Priority"><Select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as Priority })}><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></Select></Field>
          <Field label="Owner"><Input value={form.owner} onChange={(e) => setForm({ ...form, owner: e.target.value })} /></Field>
          <Field label="Due date"><Input type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></Field>
        </div>
        <Field label="Acceptance criteria" hint="One per line"><Textarea value={form.criteria} onChange={(e) => setForm({ ...form, criteria: e.target.value })} /></Field>
        {error && <ErrorNote>{error}</ErrorNote>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button onClick={submit} disabled={form.title.trim().length < 3 || saving}>{saving && <Spinner className="text-white" />} Create task</Button>
        </div>
      </div>
    </Modal>
  );
}
