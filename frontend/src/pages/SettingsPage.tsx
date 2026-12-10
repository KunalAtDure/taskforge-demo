import { CircleCheck, CircleDashed, CircleX } from 'lucide-react';
import type { ReactNode } from 'react';
import { Badge } from '@/components/ui/badge';
import { Card, CardHeader } from '@/components/ui/card';
import { ErrorNote, PageHeader, Spinner } from '@/components/ui/feedback';
import { PROVIDER_LABEL } from '@/features/factory/agentMeta';
import { useApi } from '@/hooks/useApi';
import { formatDuration, formatTokens } from '@/lib/utils';
import { api } from '@/services/api';

/** optional: not needed by any agent, so missing is fine rather than a failure */
function Check({ ok, label, detail, optional }: { ok: boolean; label: string; detail?: ReactNode; optional?: boolean }) {
  return (
    <div className="flex items-start gap-3 border-b border-line py-3 last:border-0">
      {ok ? <CircleCheck size={18} className="mt-0.5 shrink-0 text-success" /> : optional ? <CircleDashed size={18} className="mt-0.5 shrink-0 text-ink-faint" /> : <CircleX size={18} className="mt-0.5 shrink-0 text-danger" />}
      <div className="min-w-0">
        <div className="text-[13.5px] font-medium">{label}</div>
        {detail && <div className="break-words text-[12.5px] text-ink-soft">{detail}</div>}
      </div>
    </div>
  );
}

const ENV = [
  ['TASKFORGE_MODE', 'live or simulation'],
  ['GITHUB_REPO', 'owner/name of the repository that holds demo-app/'],
  ['GITHUB_APP_ID + GITHUB_APP_PRIVATE_KEY_PATH', 'preferred: the factory’s own identity, 1-hour tokens'],
  ['GITHUB_TOKEN', 'alternative: fine-grained token (contents, issues, pull requests)'],
  ['TARGET_REPO_PATH', 'local clone of GITHUB_REPO (default: this repository)'],
  ['OLLAMA_API_BASE', 'default http://localhost:11434; https://ollama.com for Ollama Cloud'],
  ['OLLAMA_API_KEY', 'only for Ollama Cloud'],
  ['PROJECTS_CONFIG_PATH', 'more applications, each in its own repository (backend/projects.yaml)'],
  ['LLM_MAX_CONCURRENCY', 'model calls in flight across all runs (default 3)'],
  ['ANTHROPIC_API_KEY · OPENAI_API_KEY · GEMINI_API_KEY', 'optional: only for agents assigned to those providers'],
];

export function SettingsPage() {
  const { data: r, error, loading } = useApi(api.readiness, [], 15000);
  return (
    <div>
      <PageHeader title="Settings and readiness" description="What the factory needs before a live run. Configuration lives in environment variables on the server, never in the browser." />
      {error && <ErrorNote>{error}</ErrorNote>}
      {loading && !r && <Spinner />}
      {r && (
        <div className="grid gap-5 xl:grid-cols-2 xl:items-start">
          <Card>
            <CardHeader title="Readiness" action={<Badge tone={r.ready ? 'green' : 'amber'}>{r.ready ? 'Ready to run' : 'Setup needed'}</Badge>} description={`Mode: ${r.mode}`} />
            <div className="px-5 pb-3">
              {(r.projects?.length ? r.projects : [{ id: 'workboard', name: 'WorkBoard', github: r.github, workspace: r.workspace }]).map((p) => (
                <div key={p.id}>
                  {(r.projects?.length ?? 0) > 1 && <h4 className="mt-3 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">{p.name}</h4>}
                  <Check ok={p.github.configured} label="GitHub configured" detail={p.github.repo ? `${p.github.repo} via ${p.github.auth}` : 'GITHUB_REPO not set'} />
                  <Check ok={p.github.connected} label="Repository reachable" detail={p.github.detail} />
                  <Check ok={p.workspace.is_git_repo} label="Local clone is a git repository" detail={p.workspace.repo_path} />
                  <Check ok={p.workspace.dependencies_installed} label={`${p.workspace.app_dir}/ dependencies installed`} detail={p.workspace.dependencies_installed ? 'node_modules present (shared read-only with worktrees)' : `Run npm ci in ${p.workspace.app_dir}/`} />
                </div>
              ))}
              {(r.projects?.length ?? 0) > 1 && <h4 className="mt-3 text-[12px] font-semibold uppercase tracking-wide text-ink-faint">Model providers</h4>}
              {Object.entries(r.providers).map(([id, p]) => {
                const used = r.agents.some((a) => a.enabled && a.provider === id);
                const detail = p.available && id === 'ollama' ? (
                  <details>
                    <summary className="cursor-pointer">{p.models.length} models available{used ? ', every assigned model among them' : ''}</summary>
                    <p className="mt-1 text-ink-faint">{p.models.join(', ') || 'none'}</p>
                  </details>
                ) : !p.available && !used ? `Optional: no agent uses it. ${p.detail}` : p.detail;
                return <Check key={id} ok={p.available} optional={!used} label={p.label} detail={detail} />;
              })}
            </div>
          </Card>
          <Card>
            <CardHeader title="Agents and models" description="Each agent must be able to call its own model. There is no automatic fallback." />
            <div className="px-5 pb-3">
              {r.agents.map((a) => <Check key={a.id} ok={a.available} label={`${a.name}: ${PROVIDER_LABEL[a.provider]} · ${a.model}`} detail={a.detail} />)}
            </div>
          </Card>
          <Card>
            <CardHeader title="Execution limits" description="Bounded execution: no agent retries indefinitely" />
            <div className="grid grid-cols-2 gap-3 p-5 text-[13px]">
              <div className="rounded-xl bg-canvas p-3"><div className="text-ink-faint">Fix attempts</div><div className="text-lg font-semibold">{r.limits.max_fix_attempts}</div></div>
              <div className="rounded-xl bg-canvas p-3"><div className="text-ink-faint">Run timeout</div><div className="text-lg font-semibold">{formatDuration(r.limits.run_timeout_seconds)}</div></div>
              <div className="rounded-xl bg-canvas p-3"><div className="text-ink-faint">Token budget per run</div><div className="text-lg font-semibold">{formatTokens(r.limits.run_token_budget)}</div></div>
              <div className="rounded-xl bg-canvas p-3"><div className="text-ink-faint">Tool steps per agent</div><div className="text-lg font-semibold">{r.limits.architect_max_steps ? `Architect ${r.limits.architect_max_steps} · Developer ${r.limits.developer_max_steps}` : r.limits.developer_max_steps}</div></div>
              {r.limits.llm_max_concurrency && <div className="rounded-xl bg-canvas p-3"><div className="text-ink-faint">Model calls at once (all runs)</div><div className="text-lg font-semibold">{r.limits.llm_max_concurrency}</div></div>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Environment variables" description="Set in .env at the repository root (see .env.example), then restart the backend" />
            <div className="overflow-x-auto p-5">
              <table className="w-full text-[12.5px]"><tbody>{ENV.map(([k, v]) => <tr key={k} className="border-b border-line last:border-0"><td className="py-2 pr-3 font-mono text-ink">{k}</td><td className="py-2 text-ink-soft">{v}</td></tr>)}</tbody></table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
