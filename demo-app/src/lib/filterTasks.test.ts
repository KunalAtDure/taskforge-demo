import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import type { Task } from '../types';
import { filterTasks } from './filterTasks';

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
    it('returns all tasks when no priorities are selected', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
    });

    it('filters by a single priority', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high'] }).map((t) => t.id)).toEqual([1, 5, 7]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['low'] }).map((t) => t.id)).toEqual([2, 6]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['medium'] }).map((t) => t.id)).toEqual([3, 4, 8]);
    });

    it('filters by multiple priorities as an OR within priorities', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high', 'low'] }).map((t) => t.id)).toEqual([1, 2, 5, 6, 7]);
    });

    it('combines query and priority filters with AND logic', () => {
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['high'] }).map((t) => t.id)).toEqual([7]);
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['low'] }).map((t) => t.id)).toEqual([]);
    });

    it('excludes tasks with unknown or missing priority values', () => {
      const malformed = [{ ...sampleTasks[0], priority: 'urgent' as unknown as Task['priority'] }];
      expect(filterTasks(malformed, { query: '', priorities: ['high'] })).toEqual([]);
    });
  });
});
