# WorkBoard (target application)

The small React + TypeScript app that TaskForge's agents modify. It is deliberately simple so a full
change fits in a live demo.

```sh
npm ci
npm run dev                 # http://localhost:5174
npm test                    # unit tests in src/
npm run test:acceptance     # human-written acceptance tests (fail until the demo feature is built)
npm run typecheck && npm run lint
```

`acceptance/` holds acceptance tests written by a human reviewer before the factory runs. Agents can read
them but cannot change them (enforced by TaskForge's workspace and by the `scope-guard` CI job).
See `AGENTS.md` for the instructions agents follow.
