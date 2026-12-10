import { Bot, Factory, GitBranch, History, LayoutDashboard, Settings, SquareKanban } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { api } from '@/services/api';
import { cn } from '@/lib/utils';

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/board', label: 'Task Boards', icon: SquareKanban },
  { to: '/factory', label: 'Factory Control Center', icon: Factory },
  { to: '/agents', label: 'Agent Registry', icon: Bot },
  { to: '/history', label: 'Execution History', icon: History },
  { to: '/github', label: 'GitHub Integration', icon: GitBranch },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell() {
  const { data: ready } = useApi(api.readiness, [], 20000);
  const sim = ready?.mode === 'simulation';
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-line bg-white lg:flex">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-ink text-white">
            <Factory size={18} />
          </div>
          <div>
            <div className="text-[15px] font-semibold leading-tight">TaskForge</div>
            <div className="text-[11.5px] text-ink-faint">Agentic Software Factory</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn('flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors', isActive ? 'bg-brand-soft text-brand' : 'text-ink-soft hover:bg-canvas hover:text-ink')
              }
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="m-3 rounded-xl border border-line bg-canvas p-3 text-[12px]">
          <div className="flex items-center justify-between">
            <span className="text-ink-soft">Mode</span>
            <span className={cn('rounded-full px-2 py-0.5 font-semibold', sim ? 'bg-amber-soft text-amber' : 'bg-success-soft text-success')}>{ready ? (sim ? 'SIMULATION' : 'LIVE') : '…'}</span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-ink-soft">Factory</span>
            <span className={cn('font-medium', ready?.ready ? 'text-success' : 'text-amber')}>{ready ? (ready.ready ? 'Ready' : 'Setup needed') : '…'}</span>
          </div>
          {(ready?.projects ?? []).map((p) => (
            <div key={p.id} className="mt-1 flex items-center gap-1.5 truncate text-ink-faint" title={`${p.name}: ${p.repo}`}>
              <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', p.ready ? 'bg-success' : 'bg-amber')} />{p.repo || 'No repository'}
            </div>
          ))}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        {sim && (
          <div className="border-b border-amber/20 bg-amber-soft px-6 py-2 text-center text-[13px] font-medium text-amber">
            Simulation mode: runs replay scripted events. No model is called and nothing is changed on GitHub.
          </div>
        )}
        <nav className="flex gap-1 overflow-x-auto border-b border-line bg-white px-3 py-2 lg:hidden">
          {NAV.map(({ to, label, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => cn('whitespace-nowrap rounded-lg px-3 py-1.5 text-[13px]', isActive ? 'bg-brand-soft text-brand' : 'text-ink-soft')}>
              {label}
            </NavLink>
          ))}
        </nav>
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1440px] px-6 py-7 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
