"""Validate the project workflow before checking design evidence."""
import re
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
D=Path('docs')
def read(name):
 p=D/(name+'.md')
 assert p.is_file(),p
 s=p.read_text()
 assert s.startswith('# ') and s.count('```')%2==0
 return s
t=read('threat-model')
rows=[x.split('|')[1:-1] for x in t.splitlines() if x.startswith('| R')]
assert len(rows)>=14 and len(set(r[0] for r in rows))==len(rows)
for r in rows:
 assert len(r)==4 and all(c.strip() for c in r) and re.search(r'\b(T\d+|Phase 7)\b',r[-1]),r
for x in ['outsider','another shop','dishonest attendant','stolen phone','forged','malicious upload']: assert x in t.lower(),x
for x in ['architecture','sync','accounting','auth']:read('decisions/'+x)
m=read('data-model')
entities=re.findall(r'^    (\w+) \{',m,re.M)
for e in 'User Shop Membership Device Product StockMovement Supplier Purchase PurchaseLine Sale SaleLine Return Account LedgerEntry Expense Customer DebtEntry MpesaTransaction AgentLog ReceiptImage ReceiptDraft SyncOperation AuditEvent'.split():assert e in entities,e
for a,b in re.findall(r'^    (\w+) [|o}{-]+ (\w+) :',m,re.M):assert a in entities and b in entities
api=read('api')
for route in ['/health','/auth/otp/request','/auth/otp/verify']:assert route in api and route in t
read('questions')
read('progress')
for f in D.rglob('*.md'):
 for link in re.findall(r'\]\(([^)]+)\)',f.read_text()):
  if not link.startswith('https://'):assert (f.parent/link).is_file(),link
print('PASS',len(rows),'threats,',len(entities),'entities, required documents, public paths and local links')
