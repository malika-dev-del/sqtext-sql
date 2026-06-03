# Database Schema

Domain: **Employees / Projects / Timesheets**

---

## Tables

### `employees`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-assigned integer ID |
| `name` | TEXT | Full name |
| `email` | TEXT UNIQUE | Work email |
| `department` | TEXT | Engineering, Marketing, Sales, HR, Finance |
| `role` | TEXT | Job title (e.g. "Tech Lead", "Data Scientist") |
| `hire_date` | TEXT | ISO-8601 date (YYYY-MM-DD) |
| `hourly_rate` | REAL | Billing/cost rate in USD per hour |

20 rows seeded across 5 departments.

---

### `projects`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-assigned integer ID |
| `name` | TEXT | Project name |
| `description` | TEXT | One-sentence description |
| `technology_stack` | TEXT | Comma-separated tech stack (e.g. "Python, FastAPI, PostgreSQL") |
| `status` | TEXT | `active` \| `completed` \| `on_hold` |
| `start_date` | TEXT | ISO-8601 date |
| `end_date` | TEXT | ISO-8601 date, NULL if ongoing |

10 rows: 6 active, 2 completed, 2 on\_hold.

---

### `timesheets`

| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-assigned integer ID |
| `employee_id` | INTEGER FK | References `employees.id` |
| `project_id` | INTEGER FK | References `projects.id` |
| `date` | TEXT | ISO-8601 date of work |
| `hours_logged` | REAL | Hours worked (e.g. 7.5) |
| `task_description` | TEXT | Short description of the work done |

~150 rows spanning 28 days ending yesterday. Employees assigned to on\_hold /
completed projects have no entries in the past 14 days (to make the "idle projects"
query interesting).

---

## Relationships

```
employees (1) ──< timesheets >── (1) projects
```

- `timesheets.employee_id` → `employees.id`
- `timesheets.project_id` → `projects.id`

---

## Design rationale

**Why this domain?**
Timesheets are a natural many-to-many join between employees and projects, which
exercises GROUP BY, HAVING, date arithmetic, and JOINs — making them rich enough to
showcase text-to-SQL across a variety of question types.

**Why TEXT dates?**
SQLite has no native DATE type; storing ISO-8601 strings allows `date()`, `strftime()`,
and lexicographic comparison to all work correctly without any type-casting.

**Why separate `technology_stack` as a plain text column?**
Normalising stacks into a separate table would be more relational, but for a 10-project
demo it adds joins without benefit. The LLM can filter with `LIKE '%Python%'` easily,
and the web-search tool can use the raw stack string to build a meaningful search query.

**Why `hourly_rate` on employees?**
It enables cost-related queries ("Which projects are using the most expensive engineers?")
without needing a separate compensation table.
