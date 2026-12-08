interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
}

export function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <label className="search">
      <span className="visually-hidden">Search tasks</span>
      <input
        type="search"
        placeholder="Search tasks"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
