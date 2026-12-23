"""Validate the project workflow before checking design evidence."""
from pathlib import Path

rules = Path("AGENTS.md").read_text()
plan = Path("task.md").read_text()
assert "automatic verification" in rules
assert "wait for the owner's written approval" not in rules
assert "then owner approval" not in plan
assert all(plan.count(f"**GATE {n}:") == 1 for n in range(5))
assert all(f"**T{n}." in plan for n in range(20))
assert all(f"docs/audits/0{n}.md" in plan for n in range(1, 5))
assert "independent human penetration test" in plan
assert "No open Critical or High findings" in plan
assert "make check" in rules
assert Path("docs/progress.md").is_file()
print("Workflow checks passed")
