import { describe, expect, it } from 'vitest';
import { getDueDateStatus, type DueDateStatus } from './dueDateStatus';
import type { Task } from '../types';

const today = new Date(2026, 11, 15); // 15 Dec 2026

function makeTask(dueDate: string, status: Task['status']): Task {
  return {
    id: 1,
    title: 'Test task',
    description: 'A task for testing due-date classification',
    status,
    priority: 'medium',
    assignee: 'Dev',
    dueDate,
  };
}

describe('getDueDateStatus', () => {
  it('returns overdue for an uncompleted task due before today', () => {
    const task = makeTask('2026-12-10', 'todo');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('overdue');
  });

  it('returns due-soon for an uncompleted task due today', () => {
    const task = makeTask('2026-12-15', 'todo');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('due-soon');
  });

  it('returns due-soon for an uncompleted task due in 2 days', () => {
    const task = makeTask('2026-12-17', 'todo');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('due-soon');
  });

  it('returns normal for an uncompleted task due in 3 days', () => {
    const task = makeTask('2026-12-18', 'todo');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('normal');
  });

  it('returns normal for a completed task with a past due date', () => {
    const task = makeTask('2026-12-01', 'completed');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('normal');
  });

  it('returns normal for a completed task with a future due date', () => {
    const task = makeTask('2026-12-20', 'completed');
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('normal');
  });

  it('returns normal for a task with a missing due date', () => {
    const task = { ...makeTask('', 'todo'), dueDate: '' };
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('normal');
  });

  it('returns normal for a task with a malformed due date', () => {
    const task = { ...makeTask('not-a-date', 'todo'), dueDate: 'not-a-date' };
    expect(getDueDateStatus(task, today)).toBe<DueDateStatus>('normal');
  });
});
