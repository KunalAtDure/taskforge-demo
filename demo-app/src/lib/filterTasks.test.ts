import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import { filterTasks, matchesPriorities } from './filterTasks';

describe('filterTasks', () => {
  it('returns every task for an empty query', () => {
    expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
  });

  it('matches title, description and assignee case-insensitively', () => {
    expect(filterTasks(sampleTasks, { query: 'INVOICE', priorities: [] }).map((t) => t.id)).toEqual([5]);
    expect(filterTasks(sampleTasks, { query: 'vpn', priorities: [] }).map((t) => t.id)).toEqual([2]);
    expect(filterTasks(sampleTasks, { query: 'meera', priorities: [] }).map((t) => t.id)).toEqual([3, 7]);
  });

  describe('priority filtering', () => {
    it('returns every task when no priorities are selected', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
    });

    it('returns only tasks matching a single selected priority', () => {
      const result = filterTasks(sampleTasks, { query: '', priorities: ['high'] });
      expect(result.map((t) => t.id)).toEqual([1, 5, 7]);
      expect(result.every((t) => t.priority === 'high')).toBe(true);
    });

    it('returns tasks matching any of multiple selected priorities', () => {
      const result = filterTasks(sampleTasks, { query: '', priorities: ['low', 'medium'] });
      expect(result.map((t) => t.id)).toEqual([2, 3, 4, 6, 8]);
      expect(result.every((t) => ['low', 'medium'].includes(t.priority))).toBe(true);
    });

    it('combines priority filter with query using logical AND', () => {
      const result = filterTasks(sampleTasks, { query: 'invoice', priorities: ['high'] });
      expect(result.map((t) => t.id)).toEqual([5]);
    });

    it('returns an empty array when priority and query filters do not overlap', () => {
      const result = filterTasks(sampleTasks, { query: 'invoice', priorities: ['low'] });
      expect(result).toEqual([]);
    });
  });

  describe('matchesPriorities', () => {
    it('returns true for an empty priority list', () => {
      const task = sampleTasks[0];
      expect(matchesPriorities(task, [])).toBe(true);
    });

    it('returns true when the task priority is in the list', () => {
      const task = sampleTasks[0];
      expect(matchesPriorities(task, ['high'])).toBe(true);
    });

    it('returns false when the task priority is not in the list', () => {
      const task = sampleTasks[0];
      expect(matchesPriorities(task, ['low', 'medium'])).toBe(false);
    });
  });
});
