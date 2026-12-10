import { CircleCheck, CircleX, Sprout } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardHeader } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { useApi } from '@/hooks/useApi';
import { api } from '@/services/api';

const POLICY = [
  ['Issue created by the demo seed or a person', 'status:todo · priority:* · factory:ready (eligible)'],
  ['Factory run starts', '+ factory:in-progress, status:in-progress · − factory:ready, status:todo'],
  ['Pull request created', '+ factory:review · − factory:in-progress · issue stays open'],
  ['Run stops (limit, error, cancel)', '+ factory:failed, status:todo · − factory:in-progress, status:in-progress'],
  ['Human merges the pull request', 'issue closed (Closes #N) · + status:done (GitHub Action)'],
];

export function GitHubPage() {
  const { data: ready, loading } = useApi(api.readiness, []);
  const [seeding, setSeeding] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const seed = async () => {
    setSeeding(true);
    setError(null);
    try {
      const r = await api.seed();
      setResult(`Created ${r.created.length} issues${r.created.length ? ` (#${r.created.join(', #')})` : ''}; ${r.skipped.length} already existed; ${r.labels} labels ensured.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSeeding(false);
    }
  };

  const gh = ready?.github;
  return (
    <div>
      <PageHeader title="GitHub Integration" description="GitHub Issues drive the factory. Tokens stay on the server." />
      {loading && <Spinner />}
      {gh && (
        <div className="grid gap-5 xl:grid-cols-2">
          <Card>
            <CardHeader title={(ready?.projects?.length ?? 0) > 1 ? 'Connections' : 'Connection'} description={(ready?.projects?.length ?? 0) > 1 ? 'One repository per application: separate code, issues, checks and deployment.' : undefined} />
            <div className="divide-y divide-line">
              {(ready?.projects?.length ? ready.projects : [{ id: 'workboard', name: 'WorkBoard', app_url: '', github: gh }]).map((p) => (
                <div key={p.id} className="space-y-3 p-5 text-[13px]">
                  {(ready?.projects?.length ?? 0) > 1 && <div className="text-[14px] font-semibold">{p.name}</div>}
                  <div className="flex items-center justify-between"><span className="text-ink-soft">Repository</span><span className="font-mono">{p.github.repo || 'not set'}</span></div>
                  <div className="flex items-center justify-between"><span className="text-ink-soft">Authentication</span><Badge tone={p.github.auth === 'github_app' ? 'green' : p.github.auth === 'token' ? 'amber' : 'red'}>{p.github.auth === 'github_app' ? 'GitHub App (short-lived token)' : p.github.auth === 'token' ? 'Personal access token' : 'none'}</Badge></div>
                  <div className="flex items-center justify-between"><span className="text-ink-soft">Status</span>{p.github.connected ? <span className="inline-flex items-center gap-1 text-success"><CircleCheck size={14} /> Connected</span> : <span className="inline-flex items-center gap-1 text-danger"><CircleX size={14} /> Not connected</span>}</div>
                  {p.app_url && <div className="flex items-center justify-between"><span className="text-ink-soft">Deployed app</span><a className="text-brand underline" href={p.app_url} target="_blank" rel="noreferrer">{p.app_url.replace('https://', '')}</a></div>}
                  <p className="rounded-lg bg-canvas p-3 text-ink-soft">{p.github.detail}</p>
                </div>
              ))}
              {gh.auth === 'token' && <p className="p-5 text-[12.5px] text-amber">With a personal token, pull requests are authored by you, so you cannot approve them yourself. A GitHub App gives the factory its own identity.</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Demonstration issues" description="Creates the labels and eight WorkBoard issues (completed, in progress and to do). Safe to run twice." />
            <div className="p-5">
              <Button onClick={seed} disabled={!gh.connected || seeding}>{seeding ? <Spinner className="text-white" /> : <Sprout size={16} />} Seed demo issues</Button>
              {result && <p className="mt-3 text-[13px] text-success">{result}</p>}
              {error && <ErrorNote className="mt-3">{error}</ErrorNote>}
            </div>
          </Card>
          <Card className="xl:col-span-2">
            <CardHeader title="Label transition policy" description="Applied by the orchestrator and the factory-issue-sync workflow" />
            <div className="overflow-x-auto p-5">
              <table className="w-full text-[13px]">
                <tbody>
                  {POLICY.map(([when, labels]) => (
                    <tr key={when} className="border-b border-line last:border-0">
                      <td className="py-2.5 pr-4 font-medium">{when}</td>
                      <td className="py-2.5 font-mono text-[12px] text-ink-soft">{labels}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
