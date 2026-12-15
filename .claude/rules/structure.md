# Project Structure

> Update this file whenever new top-level files or directories are added.

```
<Project>/
├── .claude/
│   ├── skills/                        # shared phase skills (read by Claude Code and Kiro)
│   │   ├── domain-model/SKILL.md
│   │   ├── spec-new/SKILL.md
│   │   ├── spec-requirements/         # SKILL.md + template.md (requirements.md template)
│   │   ├── review-requirements/SKILL.md
│   │   ├── spec-design/               # SKILL.md + template.md (design.md template)
│   │   ├── spec-tasks/                # SKILL.md + template.md (tasks.md template)
│   │   ├── implement-task/SKILL.md
│   │   └── review/SKILL.md
│   ├── rules/                         # shared rules (`paths` scoping for Claude Code)
│   │   ├── sdd-workflow.md            # phase-gate rules
│   │   ├── product.md                 # what/why
│   │   ├── tech.md                    # tech stack and constraints
│   │   ├── structure.md               # repo conventions, naming, layering
│   │   ├── domain-driven-design.md    # DDD pattern & layering rules
│   │   ├── solid-principles.md        # SRP rules
│   │   ├── testing.md                 # testing strategy (Playwright for UI)
│   │   ├── backend.md                 # scoped: src/**/*.py, tests/**/*.py
│   │   └── frontend.md                # scoped: frontend/src/**
│   └── settings.json                  # Claude Code permissions
├── .kiro/
│   ├── agents/                        # Kiro: one agent per phase (model, rules, permissions)
│   └── prompts/                       # Kiro: /spec-new … /review slash commands
├── AGENTS.md                          # tool-neutral index/entry point (Kiro)
├── CLAUDE.md                          # imports AGENTS.md for Claude Code
├── docs/
│   └── domain/
│       ├── glossary.md                # ubiquitous language
│       └── bounded-contexts.md        # bounded context map
├── frontend/
│   ├── public/                    # for images referenced by path/URL, not imported in components
│   ├── src/
│   │   ├── assets/
│   │   │   ├── icons/             # for icons imported directly into components
│   │   │   └── images/            # for images imported directly into components
│   │   └── components/
│   └── package.json               # single source of truth for frontend dependencies
├── specs/
│   ├── <feature-name-1>/
│   │   ├── requirements.md
│   │   ├── design.md
│   │   └── tasks.md
│   └── <feature-name-2>/
│       └── ...
├── src/<python_module>/
│   ├── domain/                    # pure business logic — zero framework/infra imports
│   │   ├── <aggregate_name>/
│   │   │   ├── entities.py        # entities (have identity)
│   │   │   ├── value_objects.py   # value objects (immutable, no identity)
│   │   │   ├── events.py          # domain events
│   │   │   ├── exceptions.py      # domain-specific exceptions
│   │   │   └── repository.py      # abstract repository interface (Protocol/ABC) — the "port"
│   │   └── shared/                # shared value objects/exceptions across aggregates
│   ├── application/                # use cases — orchestrate domain objects, no framework code
│   │   ├── <aggregate_name>/
│   │   │   ├── commands.py         # write use cases
│   │   │   ├── queries.py          # read use cases
│   │   │   └── dto.py              # data transfer objects crossing the boundary
│   ├── infrastructure/             # everything that talks to the outside world
│   │   ├── db/                     # DB connections, schema creation, session management
│   │   ├── repositories/           # concrete repo implementations — the "adapters"
│   │   └── tis/                    # adapters over tis-client (TradingItemStore, sink, lock)
│   └── api/                        # driving adapters and DI wiring (composition roots)
│       ├── cli/                    # command-line entrypoints (e.g. cron bots)
│       └── desktop/                # PySide6 desktop app: views, presenters, composition root
│                                   #   (run with `python -m market_database.api.desktop`)
├── tests/
├── .gitignore
├── pyproject.toml
└── README.md
```

## Conventions

- All backend source code lives under `src/<python_module>/`
- All web frontend source code lives under `frontend/src`
- The native desktop UI (PySide6) is Python and lives under
  `src/<python_module>/api/desktop/`, not `frontend/`. It follows the same
  container/presentation split as `frontend.md`: presenters
  (`*_presenter.py`) hold state and call use cases, views (`*_view.py`)
  only render and emit signals
- Frontend containers (data/state) are separated from presentational
  components (rendering); API access and state management live in their
  own modules, not inline in components — see `frontend.md`
- Test files mirror the backend source tree
- One spec directory per feature — specs are never shared across features
- Steering documents live under `.claude/rules/`
