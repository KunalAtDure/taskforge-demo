# WorkBoard: instructions for coding agents

WorkBoard is a small React 19 + TypeScript (strict) app built with Vite. Tests use Vitest and Testing Library.

## Structure

- `src/types.ts`: the `Task` model, `STATUSES`, `PRIORITY_LABELS`. Do not change the `Task` shape.
- `src/data/tasks.ts`: sample tasks.
- `src/lib/`: pure logic (e.g. `filterTasks.ts`). Put filtering logic here, with unit tests beside it (`*.test.ts`).
- `src/components/`: one function component per file, named exports (`export function SearchBar`).
- `src/App.tsx`: page composition and state (useState/useMemo). `App` accepts an optional `tasks` prop.
- `src/App.css`: all styles, plain CSS with BEM-like class names. No CSS frameworks.

## Conventions

- Accessible markup first: label every control; tests query by role and accessible name.
- Keep components small; no new dependencies.
- Text shown to users is plain English, sentence case.

## Commands

- `npm test`: unit tests in `src/`
- `npx vitest run acceptance/<file>`: human-written acceptance tests
- `npm run typecheck`, `npm run lint`

## Boundaries (read-only for agents)

`acceptance/`, `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `eslint.config.js`, `AGENTS.md`.
