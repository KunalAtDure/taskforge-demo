import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { TaskCard } from './TaskCard';
import type { Task } from '../types';

function taskFixture(status: Task['status']): Task {
  return {
    id: 1,
    title: 'Deploy to production',
    description: 'Release the latest build',
    status,
    priority: 'high',
    assignee: 'Alex',
    dueDate: '2025-12-31',
  };
}

describe('TaskCard', () => {
  it('shows a Done badge for completed tasks', () => {
    render(<TaskCard task={taskFixture('completed')} />);
    expect(screen.getByText('Done')).toBeInTheDocument();
  });

  it('does not show a Done badge for todo tasks', () => {
    render(<TaskCard task={taskFixture('todo')} />);
    expect(screen.queryByText('Done')).not.toBeInTheDocument();
  });

  it('does not show a Done badge for in-progress tasks', () => {
    render(<TaskCard task={taskFixture('in-progress')} />);
    expect(screen.queryByText('Done')).not.toBeInTheDocument();
  });

  it('keeps the task title as the accessible name, excluding the badge', () => {
    render(<TaskCard task={taskFixture('completed')} />);
    expect(screen.getByRole('article', { name: 'Deploy to production' })).toBeInTheDocument();
    expect(screen.queryByRole('article', { name: /Done/i })).not.toBeInTheDocument();
  });
});
