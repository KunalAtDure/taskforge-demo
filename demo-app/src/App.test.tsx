import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import App from './App';

describe('WorkBoard', () => {
  it('shows tasks in their status columns', () => {
    render(<App />);
    expect(within(screen.getByRole('region', { name: 'To Do' })).getAllByRole('article')).toHaveLength(3);
    expect(within(screen.getByRole('region', { name: 'In Progress' })).getAllByRole('article')).toHaveLength(2);
    expect(within(screen.getByRole('region', { name: 'Completed' })).getAllByRole('article')).toHaveLength(3);
  });

  it('filters the board by search text', async () => {
    render(<App />);
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search tasks' }), 'certificates');
    expect(screen.getAllByRole('article')).toHaveLength(1);
    expect(screen.getByRole('article', { name: 'Renew SSL certificates' })).toBeInTheDocument();
  });
});
