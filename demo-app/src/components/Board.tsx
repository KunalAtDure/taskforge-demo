import { STATUSES, type Task } from '../types';
import { TaskCard } from './TaskCard';

export function Board({ tasks }: { tasks: Task[] }) {
  return (
    <div className="board">
      {STATUSES.map((status) => {
        const columnTasks = tasks.filter((task) => task.status === status.id);
        return (
          <section key={status.id} className="column" aria-label={status.label}>
            <h2>
              {status.label} <span className="count">{columnTasks.length}</span>
            </h2>
            {columnTasks.map((task) => (
              <TaskCard key={task.id} task={task} />
            ))}
          </section>
        );
      })}
    </div>
  );
}
