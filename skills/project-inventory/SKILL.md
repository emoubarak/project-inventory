---
name: project-inventory
description: Keep one page per project with hosts, domains, accounts, renewal dates and checks, using project-inventory. Use when asked where a project is hosted, who the registrar is, what expires soon, what is broken, or to add or correct a project's facts.
license: MIT
---

# project-inventory

`project-inventory --help` is the reference. Settings and entry format: `docs/instance.md`.

| Need | Command |
|---|---|
| See it with invented data | `project-inventory serve --demo` |
| Write a starting config and a systemd user unit | `project-inventory install`, add `--enable` to start it |
| Where the instance is | `project-inventory config --path` |
| Run the checks once | `project-inventory collect` |
| What the reminders would change | `project-inventory reminders --dry-run` |
| Add or correct facts | edit `repos/*.json` and `projects/*.json`, or `project-inventory import-overlay FILE`, `apply-patches FILE` |
| Why something is missing | `project-inventory doctor --json` |

Store where a secret lives (path and variable name), never its value. Run `reminders --dry-run` before a first real sync.
