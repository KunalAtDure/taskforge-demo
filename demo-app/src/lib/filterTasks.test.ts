import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import { filterTasks, matchesPriorities, matchesQuery } from './filterTasks';
import type { Priority, Task } from '../types';

const tasks: Task[] = [
  { id: 1, title: 'Alpha report', description: 'Quarterly numbers', status: 'todo', priority: 'high', assignee: 'Priya', dueDate: '2026-12-20' },
  { id: 2, title: 'Beta cleanup', description: 'Remove old files', status: 'todo', priority: 'low', assignee: 'Arjun', dueDate: '2026-12-21' },
  { id: 3, title: 'Gamma review', description: 'Quarterly review', status: 'in-progress', priority: 'medium', assignee: 'Meera', dueDate: '2026-12-22' },
  { id: 4, title: 'Delta launch', description: 'Launch checklist', status: 'completed', priority: 'high', assignee: 'Sana', dueDate: '2026-12-01' },
];

describe('filterTasks', () => {
  it('returns every task for an empty query and no priorities', () => {
    expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
  });

  it('matches title, description and assignee case-insensitively', () => {
    expect(filterTasks(sampleTasks, { query: 'INVOICE', priorities: [] }).map((t) => t.id)).toEqual([5]);
    expect(filterTasks(sampleTasks, { query: 'vpn', priorities: [] }).map((t) => t.id)).toEqual([2]);
    expect(filterTasks(sampleTasks, { query: 'meera', priorities: [] }).map((t) => t.id)).toEqual([3, 7]);
  });

  describe('priority filtering', () => {
    it('returns all tasks when no priorities are selected', () => {
      expect(filterTasks(tasks, { query: '', priorities: [] })).toHaveLength(tasks.length);
    });

    it('narrows results to a single selected priority', () => {
      const high: Priority[] = ['high'];
      const low: Priority[] = ['low'];
      const medium: Priority[] = ['medium'];
      expect(filterTasks(tasks, { query: '', priorities: high }).map((t) => t.id)).toEqual([1, 4]);
      expect(filterTasks(tasks, { query: '', priorities: low }).map((t) => t.id)).toEqual([2]);
      expect(filterTasks(tasks, { query: '', priorities: medium }).map((t) => t.id)).toEqual([3]);
    });

    it('unions results when multiple priorities are selected', () => {
      const priorities: Priority[] = ['high', 'low'];
      const result = filterTasks(tasks, { query: '', priorities }).map((t) => t.id);
      expect(result).toEqual([1, 2, 4]);
    });

    it('combines query and priority with logical AND', () => {
      const medium: Priority[] = ['medium'];
      const high: Priority[] = ['high'];
      const low: Priority[] = ['low'];
      expect(filterTasks(tasks, { query: 'quarterly', priorities: medium }).map((t) => t.id)).toEqual([3]);
      expect(filterTasks(tasks, { query: 'quarterly', priorities: high }).map((t) => t.id)).toEqual([1]);
      expect(filterTasks(tasks, { query: 'quarterly', priorities: low })).toHaveLength(0);
    });

    it('ignores unknown priority values defensively', () => {
      const mixedPriorities: Priority[] = ['high', 'unknown' as Priority];
      expect(filterTasks(tasks, { query: '', priorities: mixedPriorities }).map((t) => t.id)).toEqual([1, 4]);
    });
  });

  describe('matchesPriorities', () => {
    it('returns true when no priorities are selected', () => {
      expect(matchesPriorities(tasks[0], [])).toBe(true);
    });

    it('returns true when the task priority is selected', () => {
      const priorities: Priority[] = ['high'];
      expect(matchesPriorities(tasks[0], priorities)).toBe(true);
    });

    it('returns false when the task priority is not selected', () => {
      const priorities: Priority[] = ['low'];
      expect(matchesPriorities(tasks[0], priorities)).toBe(false);
    });
  });

  describe('matchesQuery', () => {
    it('returns true for an empty query', () => {
      expect(matchesQuery(tasks[0], '')).toBe(true);
    });

    it('matches case-insensitively across title, description and assignee', () => {
      expect(matchesQuery(tasks[0], 'alpha')).toBe(true);
      expect(matchesQuery(tasks[0], 'quarterly')).toBe(true);
      expect(matchesQuery(tasks[0], 'priya')).toBe(true);
      expect(matchesQuery(tasks[0], 'missing')).toBe(false);
    });
  });
});
