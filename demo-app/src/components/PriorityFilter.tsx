import { PRIORITY_LABELS, type Priority } from '../types';

interface PriorityFilterProps {
  selected: Priority[];
  onChange: (next: Priority[]) => void;
}

export function PriorityFilter({ selected, onChange }: PriorityFilterProps) {
  const toggle = (priority: Priority) => {
    if (selected.includes(priority)) {
      onChange(selected.filter((p) => p !== priority));
    } else {
      onChange([...selected, priority]);
    }
  };

  return (
    <fieldset className="priority-filter">
      <legend className="priority-filter__legend">Priority</legend>
      {(Object.keys(PRIORITY_LABELS) as Priority[]).map((priority) => (
        <label key={priority} className="priority-filter__option">
          <input
            type="checkbox"
            checked={selected.includes(priority)}
            onChange={() => toggle(priority)}
          />
          {PRIORITY_LABELS[priority]}
        </label>
      ))}
    </fieldset>
  );
}
