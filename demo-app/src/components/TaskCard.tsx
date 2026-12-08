import { PRIORITY_LABELS, type Task } from '../types';

export function TaskCard({ task }: { task: Task }) {
  return (
    <article className="task-card" aria-label={task.title}>
      <div className="task-card__top">
        <span className={`priority priority--${task.priority}`}>{PRIORITY_LABELS[task.priority]}</span>
        <span className="task-card__id">#{task.id}</span>
      </div>
      <h3>{task.title}</h3>
      <p>{task.description}</p>
      <footer>
        <span>{task.assignee}</span>
        <time dateTime={task.dueDate}>Due {task.dueDate}</time>
      </footer>
    </article>
  );
}
