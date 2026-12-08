import type { Priority, Task } from '../types';

export interface TaskFilters {
  /** Free-text search across title, description and assignee. Case-insensitive. */
  query: string;
  /** Priorities to show. Empty means all priorities. */
  priorities?: Priority[];
}

export function matchesQuery(task: Task, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return [task.title, task.description, task.assignee].some((field) => field.toLowerCase().includes(q));
}

export function matchesPriority(task: Task, priorities: Priority[] = []): boolean {
  return priorities.length === 0 || priorities.includes(task.priority);
}

export function filterTasks(tasks: Task[], filters: TaskFilters): Task[] {
  return tasks.filter((task) => matchesQuery(task, filters.query) && matchesPriority(task, filters.priorities));
}
