# 003 · Offline recording

Android uses encrypted Drift storage scoped to user and shop. Atomically persist a UUID,
device sequence, dependencies, event time, operation payload and pending display record.
Keep keys outside the database. Retry in FIFO order with capped backoff and jitter.
Do not reorder by the device clock. Web initially requires a connection for writes and
shows offline status without pretending to have saved a record.

On receipt, authenticate again, authorize each item and serialize shop application in
server receipt order. For each operation, claim a unique shop and UUID pair, bind it to
actor, device and canonical payload, then post effects and result atomically. Identical
authorized retries return the original result. Changed payloads conflict. Return a visible
reason per rejected item. An unmet dependency is retryable after its parent succeeds.
Recheck permissions before returning any cached response. A batch can partially succeed.

On a crash before commit retry the whole item. On lost acknowledgement replay the same ID.
Replace optimistic local effects with confirmed results atomically. A corrected rejected
record links to its predecessor with a new ID. Preserve unsent records and warn before
logout or wipe. On revocation lock the queue immediately on detection and require authorized
recovery before disposal. Never sync under a different identity. Flag clock skew for review
rather than silently shifting the business date. Test all cases in T10.
