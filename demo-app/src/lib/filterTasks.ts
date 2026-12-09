import type { Priority, Task } from '../types';

export interface TaskFilters {
  /** Free-text search across title, description and assignee. Case-insensitive. */
  query: string;
  /** Selected priorities to include. Empty array means no priority filter. */
  priorities: Priority[];
}

export function matchesQuery(task: Task, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return [task.title, task.description, task.assignee].some((field) => field.toLowerCase().includes(q));
}

export function matchesPriorities(task: Task, priorities: Priority[]): boolean {
  if (priorities.length === 0) return true;
  return priorities.includes(task.priority);
}

export function filterTasks(tasks: Task[], filters: TaskFilters): Task[] {
  return tasks.filter(
    (task) => matchesQuery(task, filters.query) && matchesPriorities(task, filters.priorities),
  );
}
