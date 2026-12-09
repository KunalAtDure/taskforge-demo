import { PRIORITY_LABELS, type Priority } from '../types';

interface PriorityFilterProps {
  value: Priority[];
  onChange: (priorities: Priority[]) => void;
}

const PRIORITIES: Priority[] = ['low', 'medium', 'high'];

export function PriorityFilter({ value, onChange }: PriorityFilterProps) {
  const toggle = (priority: Priority) => {
    if (value.includes(priority)) {
      onChange(value.filter((p) => p !== priority));
    } else {
      onChange([...value, priority]);
    }
  };

  return (
    <fieldset className="priority-filter">
      <legend className="priority-filter__legend">Priority</legend>
      {PRIORITIES.map((priority) => (
        <label className="priority-filter__option" key={priority}>
          <input
            className="priority-filter__checkbox"
            type="checkbox"
            checked={value.includes(priority)}
            onChange={() => toggle(priority)}
          />
          {PRIORITY_LABELS[priority]}
        </label>
      ))}
    </fieldset>
  );
}
