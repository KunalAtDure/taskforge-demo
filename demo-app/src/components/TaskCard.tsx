import { getDueDateStatus } from '../lib/dueDateStatus';
import { PRIORITY_LABELS, type Task } from '../types';

const STATUS_LABELS: Record<ReturnType<typeof getDueDateStatus>, string | null> = {
  overdue: 'Overdue',
  'due-soon': 'Due soon',
  normal: null,
};

export function TaskCard({ task }: { task: Task }) {
  const status = getDueDateStatus(task, new Date());
  const statusLabel = STATUS_LABELS[status];

  return (
    <article className="task-card" aria-label={task.title}>
      <div className="task-card__top">
        <span className={`priority priority--${task.priority}`}>{PRIORITY_LABELS[task.priority]}</span>
        <div className="task-card__meta">
          {task.status === 'completed' && (
            <span className="task-card__badge" aria-hidden="true">Done</span>
          )}
          <span className="task-card__id">#{task.id}</span>
        </div>
      </div>
      <h3>{task.title}</h3>
      <p>{task.description}</p>
      <footer>
        <span>{task.assignee}</span>
        <span className={`task-card__due task-card__due--${status}`}>
          <time dateTime={task.dueDate}>Due {task.dueDate}</time>
          {statusLabel && <span className="task-card__due-label">{statusLabel}</span>}
        </span>
      </footer>
    </article>
  );
}
