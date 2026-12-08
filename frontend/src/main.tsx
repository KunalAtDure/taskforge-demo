import '@fontsource-variable/inter';
import './index.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { AgentsPage } from '@/pages/AgentsPage';
import { BoardPage } from '@/pages/BoardPage';
import { FactoryPage } from '@/pages/FactoryPage';
import { GitHubPage } from '@/pages/GitHubPage';
import { HistoryPage } from '@/pages/HistoryPage';
import { OverviewPage } from '@/pages/OverviewPage';
import { SettingsPage } from '@/pages/SettingsPage';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<OverviewPage />} />
          <Route path="board" element={<BoardPage />} />
          <Route path="factory" element={<FactoryPage />} />
          <Route path="factory/:runId" element={<FactoryPage />} />
          <Route path="agents" element={<AgentsPage />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="github" element={<GitHubPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
