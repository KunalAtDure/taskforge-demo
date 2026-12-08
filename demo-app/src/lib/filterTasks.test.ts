import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import type { Priority } from '../types';
import { filterTasks } from './filterTasks';

const baseFilters = { query: '', priorities: [] as Priority[] };

describe('filterTasks', () => {
  it('returns every task for an empty query', () => {
    expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
  });

  it('matches title, description and assignee case-insensitively', () => {
    expect(filterTasks(sampleTasks, { ...baseFilters, query: 'INVOICE' }).map((t) => t.id)).toEqual([5]);
    expect(filterTasks(sampleTasks, { ...baseFilters, query: 'vpn' }).map((t) => t.id)).toEqual([2]);
    expect(filterTasks(sampleTasks, { ...baseFilters, query: 'meera' }).map((t) => t.id)).toEqual([3, 7]);
  });

  describe('priority filtering', () => {
    it('returns every task when no priorities are selected', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
    });

    it('filters by a single priority', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high'] }).map((t) => t.id)).toEqual([1, 5, 7]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['medium'] }).map((t) => t.id)).toEqual([3, 4, 8]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['low'] }).map((t) => t.id)).toEqual([2, 6]);
    });

    it('uses OR logic when multiple priorities are selected', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['low', 'high'] }).map((t) => t.id)).toEqual([1, 2, 5, 6, 7]);
    });

    it('combines priority filter with query using AND logic', () => {
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['medium'] }).map((t) => t.id)).toEqual([3]);
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['high'] }).map((t) => t.id)).toEqual([7]);
    });

    it('preserves query-only behavior when priorities are empty', () => {
      expect(filterTasks(sampleTasks, { query: 'certificates', priorities: [] }).map((t) => t.id)).toEqual([3]);
    });
  });
});
