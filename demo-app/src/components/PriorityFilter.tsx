import { PRIORITY_LABELS, type Priority } from '../types';

interface PriorityFilterProps {
  selected: Priority[];
  onChange: (next: Priority[]) => void;
}

const PRIORITIES: Priority[] = ['low', 'medium', 'high'];

export function PriorityFilter({ selected, onChange }: PriorityFilterProps) {
  const toggle = (priority: Priority) => {
    if (selected.includes(priority)) {
      onChange(selected.filter((p) => p !== priority));
    } else {
      onChange([...selected, priority]);
    }
  };

  return (
    <div role="group" aria-label="Priority" className="priority-filter">
      <span className="priority-filter__legend">Priority</span>
      {PRIORITIES.map((priority) => (
        <label key={priority} className="priority-filter__option">
          <input
            type="checkbox"
            className="priority-filter__checkbox"
            checked={selected.includes(priority)}
            onChange={() => toggle(priority)}
          />
          {PRIORITY_LABELS[priority]}
        </label>
      ))}
    </div>
  );
}
