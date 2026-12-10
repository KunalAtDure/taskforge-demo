import { CircleCheck, CircleX, Coins, GitPullRequest, Loader, Timer } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Card, CardHeader } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { Timeline } from '@/features/factory/Timeline';
import { useApi } from '@/hooks/useApi';
import { formatDuration, formatTokens } from '@/lib/utils';
import { api } from '@/services/api';

function Kpi({ label, value, icon, sub, tone = 'text-ink' }: { label: string; value: ReactNode; icon?: ReactNode; sub?: string; tone?: string }) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between gap-2 text-[12.5px] text-ink-soft"><span className="truncate" title={label}>{label}</span>{icon}</div>
      <div className={`mt-2 text-[26px] font-semibold tracking-tight ${tone}`}>{value}</div>
      {sub && <div className="text-[12px] text-ink-faint">{sub}</div>}
    </Card>
  );
}

const STATUS_COLORS = ['#2563eb', '#f59e0b', '#0d9488'];

export function OverviewPage() {
  const { data, error, loading } = useApi(api.overview, [], 10000);
  if (loading && !data) return <Spinner />;
  if (error && !data) return <ErrorNote>{error}</ErrorNote>;
  const f = data!.factory;
  const b = data!.board;
  const pie = b ? [
    { name: 'To Do', value: b.by_status.todo },
    { name: 'In Progress', value: b.by_status['in-progress'] },
    { name: 'Completed', value: b.by_status.completed },
  ] : [];

  return (
    <div>
      <PageHeader title="Overview" description="Business tasks for each application and engineering runs in the factory: related, but tracked separately." />
      <h2 className="mb-3 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">{(b?.by_project?.length ?? 0) > 1 ? 'Tasks, all applications (GitHub issues)' : 'Tasks (GitHub issues)'}</h2>
      {data!.board_error && <ErrorNote className="mb-4">{data!.board_error}. <Link className="underline" to="/settings">Open Settings</Link></ErrorNote>}
      {b && (
        <div className="mb-7 grid grid-cols-2 gap-4 md:grid-cols-4">
          <Kpi label="Total tasks" value={b?.total ?? 0} sub={`${b?.completion_rate ?? 0}% completed`} />
          <Kpi label="To Do" value={b?.by_status.todo ?? 0} tone="text-brand" sub={`${b?.factory_eligible ?? 0} eligible for the factory`} />
          <Kpi label="In Progress" value={b?.by_status['in-progress'] ?? 0} tone="text-amber" sub={`${b?.overdue ?? 0} overdue`} />
          <Kpi label="Completed" value={b?.by_status.completed ?? 0} tone="text-teal" sub="issues closed" />
        </div>
      )}
      {(b?.by_project?.length ?? 0) > 1 && (
        <div className="-mt-3 mb-7 flex flex-wrap gap-2 text-[12.5px]">
          {b!.by_project!.map((p) => (
            <Link key={p.id} to={`/board?project=${p.id}`} className="rounded-full border border-line bg-white px-3 py-1 text-ink-soft hover:border-brand/40"><b className="text-ink">{p.name}</b> · {p.total} tasks · {p.completed} done · {p.factory_eligible} ready for the factory</Link>
          ))}
        </div>
      )}

      <h2 className="mb-3 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Factory runs, all applications (live mode only)</h2>
      <div className="mb-7 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Active runs" value={f.active_runs} icon={<Loader size={15} />} sub={f.active_runs ? 'running now' : 'factory idle'} />
        <Kpi label="PRs created" value={f.prs_created} icon={<GitPullRequest size={15} />} tone="text-violet" />
        <Kpi label="Successful" value={f.successful_runs} icon={<CircleCheck size={15} />} tone="text-success" sub="reached a PR" />
        <Kpi label="Stopped" value={f.failed_runs} icon={<CircleX size={15} />} tone="text-danger" sub={`${f.cancelled_runs} cancelled`} />
        <Kpi label="Avg. duration" value={formatDuration(f.avg_duration_seconds)} icon={<Timer size={15} />} sub="issue to PR" />
        <Kpi label="AI usage" value={formatTokens(f.tokens_total)} icon={<Coins size={15} />} sub={f.cost_total ? `$${f.cost_total.toFixed(2)} estimated` : 'tokens · cost not reported'} />
      </div>

      {(f.by_project?.length ?? 0) > 1 && (
        <div className="-mt-3 mb-7 flex flex-wrap gap-2 text-[12.5px]">
          {f.by_project!.map((p) => (
            <span key={p.id} className="rounded-full border border-line bg-white px-3 py-1 text-ink-soft"><b className="text-ink">{p.name}</b> · {p.runs} runs · {p.prs_created} PRs</span>
          ))}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[1fr_1fr_1.1fr]">
        <Card>
          <CardHeader title="Runs per day" description="Pull requests created vs runs stopped" />
          <div className="h-64 p-4">
            {f.runs_by_day.length ? (
              <ResponsiveContainer>
                <BarChart data={f.runs_by_day}>
                  <CartesianGrid vertical={false} stroke="#e3e8f0" />
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#7b8ba3' }} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#7b8ba3' }} tickLine={false} axisLine={false} width={24} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="pr_created" name="PR created" fill="#7c3aed" radius={[4, 4, 0, 0]} maxBarSize={40} />
                  <Bar dataKey="stopped" name="Stopped" fill="#cfd8e5" radius={[4, 4, 0, 0]} maxBarSize={40} />
                </BarChart>
              </ResponsiveContainer>
            ) : <p className="grid h-full place-items-center text-[13px] text-ink-faint">No live runs yet.</p>}
          </div>
        </Card>
        <Card>
          <CardHeader title="Tasks by status" description="Every application, from GitHub issue state and labels" />
          <div className="h-64 p-4">
            {pie.length ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={pie} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2}>
                    {pie.map((_, i) => <Cell key={i} fill={STATUS_COLORS[i]} />)}
                  </Pie>
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            ) : <p className="grid h-full place-items-center text-[13px] text-ink-faint">No board data.</p>}
          </div>
        </Card>
        <Card className="flex max-h-[340px] flex-col">
          <CardHeader title="Recent activity" description="Latest factory events, newest first" />
          <div className="mt-3 min-h-0 flex-1 overflow-y-auto border-t border-line">
            <Timeline events={data!.activity} showDetail={false} follow={false} />
          </div>
        </Card>
      </div>
    </div>
  );
}
