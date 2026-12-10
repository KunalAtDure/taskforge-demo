import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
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
    it('returns every task when no priorities are selected', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: [] })).toHaveLength(sampleTasks.length);
    });

    it('filters to a single selected priority', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high'] }).map((t) => t.id)).toEqual([1, 5, 7]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['low'] }).map((t) => t.id)).toEqual([2, 6]);
      expect(filterTasks(sampleTasks, { query: '', priorities: ['medium'] }).map((t) => t.id)).toEqual([3, 4, 8]);
    });

    it('filters to multiple selected priorities using OR semantics', () => {
      expect(filterTasks(sampleTasks, { query: '', priorities: ['high', 'low'] }).map((t) => t.id)).toEqual([
        1, 2, 5, 6, 7,
      ]);
    });

    it('combines priority filter with the search query', () => {
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['high'] }).map((t) => t.id)).toEqual([7]);
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['medium'] }).map((t) => t.id)).toEqual([3]);
      expect(filterTasks(sampleTasks, { query: 'meera', priorities: ['low'] }).map((t) => t.id)).toEqual([]);
    });
  });
});
