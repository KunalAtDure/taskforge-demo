import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import type { Priority } from '../types';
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
    it('returns every task when priorities is empty', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
    });

    it('filters by a single priority', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high'] }).map((t) => t.id)).toEqual([1, 5, 7]);
    });

    it('filters by multiple priorities', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['low', 'high'] }).map((t) => t.id)).toEqual([1, 2, 5, 6, 7]);
    });

    it('combines query and priorities with AND', () => {
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['high'] }).map((t) => t.id)).toEqual([7]);
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['low'] })).toHaveLength(0);
    });

    it('compares priorities case-sensitively against the Priority union', () => {
      const badPriorities = ['High'] as unknown as Priority[];
      expect(filterTasks(sampleTasks, { query: '', priorities: badPriorities })).toHaveLength(0);
    });
  });
});
