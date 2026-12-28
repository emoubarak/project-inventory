# Product: project-inventory

## Surface & Mode
- Platform: web page on the local machine or tailnet, standalone or framed in the hub (`in-hub`, hub-owned theme); desktop 1440, mobile 390 / touch 448.
- Mode: Operate (a directory of real projects and what needs a gesture).

## Users & Job
- Primary user: a solo developer owning many projects, hosts, domains, accounts and client sites.
- Core job: see each project's state and links, find what is broken or expiring, and know where hosts, accounts and secrets live.
- Day-1 experience: empty states say "No project matches" with a reset; the demo shows invented projects; errors say what failed with a Retry button.

## Mental Model (<= 4 objects)
1. Sidebar: views (Projects, Problems, Renewals, Accounts, Released domains), search, project list and Check now.
2. Projects: cards with status and trouble count; one project page with Needs you, Essentials, Parts and folded All details.
3. Problems / Renewals: alerts and dates by severity; dismiss or restore; auto-renewing items stay quiet.
4. Accounts / Released domains: which host, account and email each project depends on; released domains and their end date.

## Real Volume & Constraints (measured 2026-12-29 on the live instance)
- Live instance: 50+ projects across host, domain, account and release records; demo has 3 projects, 4 alerts, 2 renewals.
- Preserved: every view, filter, search, dismiss/restore, copy button, details fold, theme cycle (auto/light/dark), `/` search shortcut, Retry states, hub protocol, `/api/*` endpoints and CLI.
- Folded: All details, dismissed alerts, archived projects behind a toggle, unknown accounts and email addresses behind folds.

## Surfaces
- Light and dark neutral themes, token-only colors; touch 44 px targets, 16 px inputs; keyboard focus visible, Escape/native controls, reduced motion.
