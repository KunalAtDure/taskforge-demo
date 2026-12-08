import { History } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { EmptyState, ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { RUN_STATE_LABEL } from '@/features/factory/agentMeta';
import { useApi } from '@/hooks/useApi';
import { formatDuration, formatTokens, relative } from '@/lib/utils';
import { api } from '@/services/api';

export function HistoryPage() {
  const { data, error, loading } = useApi(api.runs, [], 8000);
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
                {['Run', 'Issue', 'Mode', 'State', 'Fix attempts', 'Tokens', 'Duration', 'Pull request', 'Started'].map((h) => <th key={h} className="px-4 py-3 font-medium">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.runs.map((r) => (
                <tr key={r.id} onClick={() => navigate(`/factory/${r.id}`)} className="cursor-pointer border-b border-line last:border-0 hover:bg-canvas">
                  <td className="px-4 py-3 font-mono">#{r.id}</td>
                  <td className="max-w-[320px] truncate px-4 py-3">#{r.issue_number} {r.issue_title}</td>
                  <td className="px-4 py-3">{r.mode === 'simulation' ? <Badge tone="amber">simulation</Badge> : <Badge tone="green">live</Badge>}</td>
                  <td className="px-4 py-3"><Badge tone={r.state === 'pr_created' ? 'green' : r.state === 'failed' ? 'red' : ['requires_human', 'cancelled'].includes(r.state) ? 'amber' : 'blue'}>{RUN_STATE_LABEL[r.state]}</Badge></td>
                  <td className="px-4 py-3">{r.fix_attempts}</td>
                  <td className="px-4 py-3">{formatTokens(r.tokens_total)}</td>
                  <td className="px-4 py-3">{formatDuration(r.duration_seconds)}</td>
                  <td className="px-4 py-3">{r.pr_url ? <a href={r.pr_url} onClick={(e) => e.stopPropagation()} target="_blank" rel="noreferrer" className="text-violet underline">#{r.pr_number}</a> : '–'}</td>
                  <td className="px-4 py-3 text-ink-soft">{relative(r.started_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  );
}
