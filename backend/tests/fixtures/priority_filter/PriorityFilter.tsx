import { PRIORITY_LABELS, type Priority } from '../types';

const PRIORITIES: Priority[] = ['low', 'medium', 'high'];

interface PriorityFilterProps {
  selected: Priority[];
  onChange: (selected: Priority[]) => void;
}

export function PriorityFilter({ selected, onChange }: PriorityFilterProps) {
  const toggle = (priority: Priority) =>
    onChange(selected.includes(priority) ? selected.filter((p) => p !== priority) : [...selected, priority]);

  return (
    <fieldset className="priority-filter" role="group" aria-label="Priority">
      <legend className="visually-hidden">Priority</legend>
      {PRIORITIES.map((priority) => (
        <label key={priority}>
          <input type="checkbox" checked={selected.includes(priority)} onChange={() => toggle(priority)} />
          {PRIORITY_LABELS[priority]}
        </label>
      ))}
    </fieldset>
  );
}
