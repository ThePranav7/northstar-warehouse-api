"""Vercel build hook: migrate and seed only against an explicit durable DB."""

import os
import subprocess
import sys


def run(*args: str) -> None:
    subprocess.run([sys.executable, "manage.py", *args], check=True)


def main() -> None:
    if not os.environ.get("DATABASE_URL"):
        print("DATABASE_URL is not configured; skipping hosted migrations and demo seeding.")
        return

    run("migrate", "--noinput")
    seed_variables = (
        "EVAL_ADMIN_PASSWORD",
        "EVAL_AUDITOR_PASSWORD",
        "EVAL_TECHNICIAN_PASSWORD",
    )
    if not all(os.environ.get(name) for name in seed_variables):
        print("Evaluation passwords are not configured; demo seeding is skipped.")
        return

    run("seed_demo")


if __name__ == "__main__":
    main()
