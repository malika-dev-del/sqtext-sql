#!/usr/bin/env python3
"""
Seed the SQLite database with realistic employees / projects / timesheets data.

Run once before starting the agent:
    python seed.py
"""
from __future__ import annotations

import os
import random
import sqlite3
from datetime import date, timedelta
from typing import List, Tuple

DB_DIR = os.path.join(os.path.dirname(__file__), "data")
DB_PATH = os.path.join(DB_DIR, "company.db")

random.seed(42)

# ── Static data ───────────────────────────────────────────────────────────────

EMPLOYEES = [
    (1,  "Alice Chen",       "alice@corp.io",      "Engineering", "Tech Lead",            "2020-03-15", 95.0),
    (2,  "Bob Kumar",        "bob@corp.io",         "Engineering", "Backend Developer",    "2022-06-01", 70.0),
    (3,  "Carol Smith",      "carol@corp.io",       "Marketing",   "Marketing Manager",    "2019-11-20", 85.0),
    (4,  "David Lee",        "david@corp.io",       "Engineering", "DevOps Engineer",      "2021-02-10", 80.0),
    (5,  "Emma Wilson",      "emma@corp.io",        "Sales",       "Sales Representative", "2023-01-05", 55.0),
    (6,  "Frank Garcia",     "frank@corp.io",       "HR",          "HR Manager",           "2018-07-22", 75.0),
    (7,  "Grace Kim",        "grace@corp.io",       "Engineering", "Data Scientist",       "2021-09-14", 90.0),
    (8,  "Henry Brown",      "henry@corp.io",       "Finance",     "Financial Analyst",    "2020-05-30", 72.0),
    (9,  "Iris Davis",       "iris@corp.io",        "Engineering", "Frontend Developer",   "2022-11-01", 68.0),
    (10, "Jack Martinez",    "jack@corp.io",        "Sales",       "Sales Manager",        "2017-04-18", 88.0),
    (11, "Kate Thompson",    "kate@corp.io",        "Marketing",   "Content Writer",       "2023-03-07", 52.0),
    (12, "Liam Anderson",    "liam@corp.io",        "Engineering", "Backend Developer",    "2022-08-15", 69.0),
    (13, "Mia Jackson",      "mia@corp.io",         "Finance",     "Accountant",           "2021-01-25", 65.0),
    (14, "Noah White",       "noah@corp.io",        "Engineering", "ML Engineer",          "2020-10-12", 92.0),
    (15, "Olivia Harris",    "olivia@corp.io",      "HR",          "HR Coordinator",       "2023-06-19", 48.0),
    (16, "Peter Clark",      "peter@corp.io",       "Sales",       "Sales Representative", "2022-02-28", 55.0),
    (17, "Quinn Lewis",      "quinn@corp.io",       "Marketing",   "SEO Specialist",       "2021-07-04", 58.0),
    (18, "Rachel Robinson",  "rachel@corp.io",      "Engineering", "QA Engineer",          "2020-12-01", 66.0),
    (19, "Sam Walker",       "sam@corp.io",         "Engineering", "Senior Developer",     "2019-03-22", 88.0),
    (20, "Tanya Young",      "tanya@corp.io",       "Engineering", "Cloud Architect",      "2018-09-10", 98.0),
]

# (id, name, description, technology_stack, status, start_date, end_date)
PROJECTS = [
    (1,  "Project Prometheus",      "Core API platform rebuild",                       "Python, FastAPI, PostgreSQL",              "active",    "2025-01-10", None),
    (2,  "DataWave Analytics",      "Real-time data pipeline for business insights",   "Python, Apache Kafka, Apache Spark",       "active",    "2025-03-01", None),
    (3,  "CloudMigration X",        "Lift-and-shift of on-prem services to AWS",       "AWS, Terraform, Docker, Kubernetes",       "completed", "2024-06-01", "2025-02-28"),
    (4,  "Mobile Portal",           "Customer-facing mobile app",                      "React Native, Node.js, MongoDB",           "active",    "2025-04-15", None),
    (5,  "AI Assistant",            "Internal LLM-powered support agent",              "Python, LangChain, OpenAI, ChromaDB",      "active",    "2025-05-01", None),
    (6,  "Legacy Modernization",    "Rewrite Java monolith to microservices",          "Java, Spring Boot, MySQL",                 "on_hold",   "2024-09-01", None),
    (7,  "Security Audit Platform", "Automated vulnerability scanning pipeline",       "Python, Bash, Nessus API",                 "completed", "2024-04-01", "2024-12-15"),
    (8,  "E-Commerce Platform",     "B2C online store with recommendations",           "React, Django, PostgreSQL, Redis",         "active",    "2025-02-20", None),
    (9,  "Customer Analytics",      "360-degree customer dashboard",                   "Python, Tableau, Snowflake, dbt",          "active",    "2025-03-10", None),
    (10, "DevOps Automation",       "CI/CD and infra-as-code standardisation",         "Kubernetes, Helm, ArgoCD, GitHub Actions", "active",    "2025-04-01", None),
]

# Employee -> project assignments: {employee_id: [project_ids]}
ASSIGNMENTS = {
    1:  [1, 8],
    2:  [1, 4],
    3:  [9],
    4:  [3, 10],
    5:  [9],
    6:  [6],
    7:  [2, 5],
    8:  [9],
    9:  [4, 8],
    10: [9],
    11: [9],
    12: [1, 2],
    13: [6],
    14: [5, 2],
    15: [6],
    16: [9],
    17: [9],
    18: [1, 4],
    19: [1, 10],
    20: [3, 10],
}

TASKS = {
    1:  ["API endpoint development", "Code review", "Architecture planning", "Bug fixes"],
    2:  ["Kafka consumer setup", "Data pipeline debugging", "Schema design", "Testing"],
    3:  ["AWS resource provisioning", "Terraform module writing", "Cost optimisation"],
    4:  ["React Native screens", "Node.js API integration", "MongoDB schema design"],
    5:  ["Prompt engineering", "Vector store setup", "Tool integration", "Testing"],
    6:  ["Module refactoring", "DB migration scripts", "Code review", "Documentation"],
    7:  ["Vulnerability scan", "Report writing", "Remediation tracking"],
    8:  ["React components", "Django views", "PostgreSQL queries", "Redis caching"],
    9:  ["Dashboard design", "dbt models", "Snowflake queries", "Stakeholder review"],
    10: ["Helm chart updates", "ArgoCD pipeline", "GitHub Actions workflows"],
}


def _generate_timesheets(today: date) -> List[Tuple]:
    """Generate timesheet rows spanning 28 weekdays ending yesterday."""
    rows: List[Tuple] = []
    ts_id = 1
    window_start = today - timedelta(days=28)

    # project status lookup: {id: status}
    proj_status = {p[0]: p[4] for p in PROJECTS}

    for emp_id, proj_ids in ASSIGNMENTS.items():
        current = window_start
        while current < today:
            if current.weekday() >= 5:  # skip Saturday/Sunday
                current += timedelta(days=1)
                continue

            days_ago = (today - current).days
            for pid in proj_ids:
                status = proj_status[pid]
                # on_hold / completed projects: only log hours older than 14 days
                if status in ("completed", "on_hold") and days_ago <= 14:
                    continue

                # Heavy hitters: employees 1, 14, 19, 20 log more hours last week
                last_week = days_ago <= 7
                high_load = emp_id in (1, 14, 19, 20) and last_week

                if random.random() < 0.82:
                    if high_load:
                        hours = round(random.uniform(7.0, 11.0), 1)
                    else:
                        hours = round(random.uniform(3.0, 8.0), 1)
                    task = random.choice(TASKS[pid])
                    rows.append((ts_id, emp_id, pid, current.isoformat(), hours, task))
                    ts_id += 1

            current += timedelta(days=1)

    return rows


def create_tables(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        DROP TABLE IF EXISTS timesheets;
        DROP TABLE IF EXISTS projects;
        DROP TABLE IF EXISTS employees;

        CREATE TABLE employees (
            id           INTEGER PRIMARY KEY,
            name         TEXT    NOT NULL,
            email        TEXT    NOT NULL UNIQUE,
            department   TEXT    NOT NULL,
            role         TEXT    NOT NULL,
            hire_date    TEXT    NOT NULL,
            hourly_rate  REAL    NOT NULL
        );

        CREATE TABLE projects (
            id                INTEGER PRIMARY KEY,
            name              TEXT    NOT NULL,
            description       TEXT,
            technology_stack  TEXT,
            status            TEXT    NOT NULL CHECK(status IN ('active','completed','on_hold')),
            start_date        TEXT    NOT NULL,
            end_date          TEXT
        );

        CREATE TABLE timesheets (
            id                INTEGER PRIMARY KEY,
            employee_id       INTEGER NOT NULL REFERENCES employees(id),
            project_id        INTEGER NOT NULL REFERENCES projects(id),
            date              TEXT    NOT NULL,
            hours_logged      REAL    NOT NULL,
            task_description  TEXT
        );
    """)


def seed(conn: sqlite3.Connection, today: date) -> int:
    conn.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?)", EMPLOYEES)
    conn.executemany("INSERT INTO projects VALUES (?,?,?,?,?,?,?)", PROJECTS)
    rows = _generate_timesheets(today)
    conn.executemany("INSERT INTO timesheets VALUES (?,?,?,?,?,?)", rows)
    conn.commit()
    return len(rows)


def main() -> None:
    os.makedirs(DB_DIR, exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"Removed existing database: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    create_tables(conn)
    today = date.today()
    n_rows = seed(conn, today)
    conn.close()

    print(f"Database created : {DB_PATH}")
    print(f"  {len(EMPLOYEES):>4} employees")
    print(f"  {len(PROJECTS):>4} projects")
    print(f"  {n_rows:>4} timesheet rows (28 days ending {today - timedelta(days=1)})")

    # Quick sanity checks
    conn = sqlite3.connect(DB_PATH)
    last_week_start = (today - timedelta(days=today.weekday() + 7)).isoformat()
    last_week_end   = (today - timedelta(days=today.weekday() + 1)).isoformat()
    cur = conn.execute(
        "SELECT e.name, ROUND(SUM(t.hours_logged), 1) AS total "
        "FROM timesheets t JOIN employees e ON e.id = t.employee_id "
        "WHERE t.date BETWEEN ? AND ? "
        "GROUP BY t.employee_id HAVING total > 40 ORDER BY total DESC",
        (last_week_start, last_week_end),
    )
    over40 = cur.fetchall()
    print(f"\nEmployees with >40 h last week ({last_week_start} to {last_week_end}):")
    for name, hrs in over40:
        print(f"  {name}: {hrs} h")

    cutoff = (today - timedelta(days=14)).isoformat()
    cur = conn.execute(
        "SELECT p.name, p.status FROM projects p "
        "WHERE p.id NOT IN ("
        "  SELECT DISTINCT project_id FROM timesheets WHERE date >= ?"
        ")",
        (cutoff,),
    )
    idle = cur.fetchall()
    print(f"\nProjects idle for the past 14 days (since {cutoff}):")
    for name, status in idle:
        print(f"  {name} ({status})")
    conn.close()


if __name__ == "__main__":
    main()
