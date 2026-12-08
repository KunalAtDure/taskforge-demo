import type { Task } from '../types';

export const sampleTasks: Task[] = [
  { id: 1, title: 'Draft Q1 hiring plan', description: 'Headcount and roles for the platform team.', status: 'todo', priority: 'high', assignee: 'Priya', dueDate: '2026-12-18' },
  { id: 2, title: 'Update onboarding checklist', description: 'Add the new VPN and SSO steps.', status: 'todo', priority: 'low', assignee: 'Arjun', dueDate: '2026-12-22' },
  { id: 3, title: 'Renew SSL certificates', description: 'Certificates for the client portal expire in January.', status: 'todo', priority: 'medium', assignee: 'Meera', dueDate: '2026-12-15' },
  { id: 4, title: 'Prepare sprint review deck', description: 'Summarise delivered stories and demo links.', status: 'in-progress', priority: 'medium', assignee: 'Kunal', dueDate: '2026-12-11' },
  { id: 5, title: 'Fix invoice export rounding', description: 'Totals differ by one paisa on large invoices.', status: 'in-progress', priority: 'high', assignee: 'Sana', dueDate: '2026-12-10' },
  { id: 6, title: 'Archive old project boards', description: 'Move 2025 boards to the archive workspace.', status: 'completed', priority: 'low', assignee: 'Arjun', dueDate: '2026-12-01' },
  { id: 7, title: 'Set up staging database backups', description: 'Nightly snapshots with 7-day retention.', status: 'completed', priority: 'high', assignee: 'Meera', dueDate: '2026-11-28' },
  { id: 8, title: 'Publish holiday calendar', description: 'Share the 2027 office holiday calendar.', status: 'completed', priority: 'medium', assignee: 'Priya', dueDate: '2026-12-02' },
];
