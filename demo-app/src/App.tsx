import { useMemo, useState } from 'react';
import { Board } from './components/Board';
import { PriorityFilter } from './components/PriorityFilter';
import { SearchBar } from './components/SearchBar';
import { sampleTasks } from './data/tasks';
import { filterTasks } from './lib/filterTasks';
import type { Priority, Task } from './types';
import './App.css';

export default function App({ tasks = sampleTasks }: { tasks?: Task[] }) {
  const [query, setQuery] = useState('');
  const [priorities, setPriorities] = useState<Priority[]>([]);
  const visible = useMemo(
    () => filterTasks(tasks, { query, priorities }),
    [tasks, query, priorities],
  );

  return (
    <main className="app">
      <header className="app__header">
        <h1>WorkBoard</h1>
        <div className="toolbar">
          <SearchBar value={query} onChange={setQuery} />
          <PriorityFilter selected={priorities} onChange={setPriorities} />
        </div>
      </header>
      {visible.length === 0 ? (
        <p className="empty-state">No tasks match your filters</p>
      ) : (
        <Board tasks={visible} />
      )}
    </main>
  );
}
