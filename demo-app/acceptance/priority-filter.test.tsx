/**
 * Acceptance tests for "Add priority filtering to the WorkBoard task list".
 * Written by a human reviewer. Protected: the factory's agents may not modify
 * anything under demo-app/acceptance/ (enforced by the workspace and by CI).
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import App from '../src/App';
import type { Task } from '../src/types';

const tasks: Task[] = [
  { id: 1, title: 'Alpha report', description: 'Quarterly numbers', status: 'todo', priority: 'high', assignee: 'Priya', dueDate: '2026-12-20' },
  { id: 2, title: 'Beta cleanup', description: 'Remove old files', status: 'todo', priority: 'low', assignee: 'Arjun', dueDate: '2026-12-21' },
  { id: 3, title: 'Gamma review', description: 'Quarterly review', status: 'in-progress', priority: 'medium', assignee: 'Meera', dueDate: '2026-12-22' },
  { id: 4, title: 'Delta launch', description: 'Launch checklist', status: 'completed', priority: 'high', assignee: 'Sana', dueDate: '2026-12-01' },
];

const visibleTitles = () =>
  screen.queryAllByRole('article').map((card) => card.getAttribute('aria-label')).sort();

const priorityGroup = () => screen.getByRole('group', { name: 'Priority' });

describe('Priority filter (acceptance)', () => {
  it('offers Low, Medium and High as checkboxes in a "Priority" group, none checked by default', () => {
    render(<App tasks={tasks} />);
    const group = priorityGroup();
    for (const name of ['Low', 'Medium', 'High']) {
      const box = Array.from(group.querySelectorAll('input[type="checkbox"]')).find(
        (el) => el.closest('label')?.textContent?.trim() === name,
      );
      expect(box, `checkbox labelled ${name}`).toBeDefined();
      expect(box).not.toBeChecked();
    }
    expect(visibleTitles()).toHaveLength(4);
  });

  it('shows only tasks of the selected priority', async () => {
    render(<App tasks={tasks} />);
    await userEvent.click(screen.getByRole('checkbox', { name: 'High' }));
    expect(visibleTitles()).toEqual(['Alpha report', 'Delta launch']);
  });

  it('supports selecting more than one priority', async () => {
    render(<App tasks={tasks} />);
    await userEvent.click(screen.getByRole('checkbox', { name: 'High' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Low' }));
    expect(visibleTitles()).toEqual(['Alpha report', 'Beta cleanup', 'Delta launch']);
  });

  it('shows every task again when all priorities are cleared', async () => {
    render(<App tasks={tasks} />);
    const high = screen.getByRole('checkbox', { name: 'High' });
    await userEvent.click(high);
    await userEvent.click(high);
    expect(visibleTitles()).toHaveLength(4);
  });

  it('combines with the existing search', async () => {
    render(<App tasks={tasks} />);
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search tasks' }), 'quarterly');
    await userEvent.click(screen.getByRole('checkbox', { name: 'Medium' }));
    expect(visibleTitles()).toEqual(['Gamma review']);
  });

  it('shows a clear empty state when nothing matches', async () => {
    render(<App tasks={tasks} />);
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search tasks' }), 'launch');
    await userEvent.click(screen.getByRole('checkbox', { name: 'Low' }));
    expect(visibleTitles()).toHaveLength(0);
    expect(screen.getByText('No tasks match your filters')).toBeInTheDocument();
  });
});
