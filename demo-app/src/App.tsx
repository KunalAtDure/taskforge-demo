import { useMemo, useState } from 'react';
import { Board } from './components/Board';
import { SearchBar } from './components/SearchBar';
import { sampleTasks } from './data/tasks';
import { filterTasks } from './lib/filterTasks';
import type { Task } from './types';
import './App.css';

export default function App({ tasks = sampleTasks }: { tasks?: Task[] }) {
  const [query, setQuery] = useState('');
  const visible = useMemo(() => filterTasks(tasks, { query }), [tasks, query]);

  return (
    <main className="app">
      <header className="app__header">
        <h1>WorkBoard</h1>
        <div className="toolbar">
          <SearchBar value={query} onChange={setQuery} />
        </div>
      </header>
      <Board tasks={visible} />
    </main>
  );
}
