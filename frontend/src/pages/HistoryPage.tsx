import { History } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { EmptyState, ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { runStatus } from '@/features/factory/agentMeta';
import { useApi } from '@/hooks/useApi';
import { formatDuration, formatTokens, relative } from '@/lib/utils';
import { api } from '@/services/api';

export function HistoryPage() {
  const { data, error, loading } = useApi(api.runs, [], 8000);
  const { data: prs } = useApi(api.runPullRequests, [], 15000);
  const { data: projectsData } = useApi(api.projects, []);
  const names = Object.fromEntries((projectsData?.projects ?? []).map((p) => [p.id, p.name]));
  const multi = (projectsData?.projects.length ?? 0) > 1;
  const navigate = useNavigate();
  return (
    <div>
      <PageHeader title="Execution History" description="Every run is persisted: agents, model calls, tool calls, checks and events." />
      {error && <ErrorNote>{error}</ErrorNote>}
      {loading && !data && <Spinner />}
      {data && (data.runs.length === 0 ? (
        <Card><EmptyState icon={<History />} title="No runs yet">Start one from the Factory Control Center.</EmptyState></Card>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-line text-left text-[12px] text-ink-faint">
                {['Run', ...(multi ? ['Application'] : []), 'Issue', 'Mode', 'Status', 'Fixes', 'Tokens', 'Duration', 'Pull request', 'Started'].map((h) => <th key={h} className="whitespace-nowrap px-4 py-3 font-medium">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.runs.map((r) => {
                const status = runStatus(r, prs?.pull_requests);
                return (
                <tr key={r.id} onClick={() => navigate(`/factory/${r.id}?project=${r.project}`)} className="cursor-pointer border-b border-line last:border-0 hover:bg-canvas">
                  <td className="px-4 py-3 font-mono">#{r.id}</td>
                  {multi && <td className="whitespace-nowrap px-4 py-3 font-medium">{names[r.project] ?? r.project}</td>}
                  <td className="min-w-[220px] px-4 py-3"><span className="line-clamp-2">#{r.issue_number} {r.issue_title}</span></td>
                  <td className="px-4 py-3">{r.mode === 'simulation' ? <Badge tone="amber">simulation</Badge> : <Badge tone="green">live</Badge>}</td>
                  <td className="px-4 py-3"><Badge tone={status.tone}>{status.label}</Badge></td>
                  <td className="px-4 py-3">{r.fix_attempts}</td>
                  <td className="px-4 py-3">{formatTokens(r.tokens_total)}</td>
                  <td className="whitespace-nowrap px-4 py-3">{formatDuration(r.duration_seconds)}</td>
                  <td className="px-4 py-3">{r.pr_url ? <a href={r.pr_url} onClick={(e) => e.stopPropagation()} target="_blank" rel="noreferrer" className="text-violet underline">#{r.pr_number}</a> : '–'}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-ink-soft">{relative(r.started_at)}</td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  );
}
