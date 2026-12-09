import type { Task } from '../types';

export type DueDateStatus = 'overdue' | 'due-soon' | 'normal';

/**
 * Classify a task's due date relative to a caller-supplied local calendar date.
 *
 * - Completed tasks are always 'normal'.
 * - Missing or malformed dueDate strings are treated as 'normal'.
 * - Overdue (before today) -> 'overdue'.
 * - Due today or within the next 2 days (inclusive) -> 'due-soon'.
 * - More than 2 days away -> 'normal'.
 *
 * The function is pure: it does not read the system clock and uses the provided
 * `today` argument as the reference date.
 */
export function getDueDateStatus(task: Task, today: Date): DueDateStatus {
  if (task.status === 'completed') {
    return 'normal';
  }

  const dueDate = parseLocalDate(task.dueDate);
  if (!dueDate) {
    return 'normal';
  }

  const todayStart = startOfDay(today);
  const diffDays = Math.round((dueDate.getTime() - todayStart.getTime()) / 86_400_000);

  if (diffDays < 0) {
    return 'overdue';
  }

  if (diffDays <= 2) {
    return 'due-soon';
  }

  return 'normal';
}

function parseLocalDate(value: string): Date | null {
  if (!value || typeof value !== 'string') {
    return null;
  }

  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) {
    return null;
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);

  if (month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }

  const date = new Date(year, month - 1, day);

  // Defensive: ensure the parsed date matches the supplied components.
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) {
    return null;
  }

  return date;
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}
