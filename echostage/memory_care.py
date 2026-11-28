"""Keeps EchinoAI's Hopfield memories small, fast and useful FOREVER (they would otherwise grow with every case).

When a memory goes over its cap it is consolidated down to 90% of the cap (so it does not run on every case):

  1. MERGE near-duplicates: two patterns of the same stage with cosine similarity >= DUP_SIM become one pattern
     with count = c1 + c2. The modern Hopfield vote uses softmax(beta * X.q + log(count)), so a merged pattern
     pulls exactly as hard as the copies did: the memory's answer does not change.
  2. ERASE "easy" patterns, oldest first: a pattern whose stage the REST of the memory already votes for with
     >= EASY_VOTE (leave-one-out) adds nothing. Its count is handed to its nearest same-stage neighbour, so the
     stage's weight in the vote is kept (the memory summarises instead of forgetting).
  3. If still too big: erase the oldest unprotected patterns (same hand-over of counts).

Never erased: protected patterns (an anchor set of base reference cases chosen to cover each stage, so the
memory cannot drift away from the WHO definitions), hard / boundary cases (step 2 only removes easy ones),
and the last MIN_PER_STAGE patterns of any stage (rare stages are never forgotten).

What is erased here is only the working memory. Confirmed cases stay in the learning record (archived), and the
sign-off / audit log is never erased.
"""
import os
import shutil

import numpy as np

DUP_SIM = 0.98
EASY_VOTE = 0.90
MIN_PER_STAGE = 30
DISK_MIN_FREE_FRAC = 0.10       # learning pauses below 10% free space (the app keeps working)
DISK_MIN_FREE_GB = 1.0


def _l2n(a):
    a = np.asarray(a, dtype=np.float32)
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def anchors(X, y, per_class=40):
    """Farthest-point (k-centre) picks per stage: a small set that still covers each stage's variety."""
    X = _l2n(X)
    out = np.zeros(len(y), bool)
    for c in np.unique(y):
        idx = np.where(y == c)[0]
        if len(idx) <= per_class:
            out[idx] = True
            continue
        Xc = X[idx]
        centre = Xc.mean(0)
        first = int(np.argmin(Xc @ centre))            # start at the most unusual one
        chosen = [first]
        d = 1 - Xc @ Xc[first]
        for _ in range(per_class - 1):
            j = int(np.argmax(d))
            chosen.append(j)
            d = np.minimum(d, 1 - Xc @ Xc[j])
        out[idx[chosen]] = True
    return out


def consolidate(X, y, count=None, protected=None, order=None, cap=5000, target=None, beta=12.0,
                dup_sim=DUP_SIM, easy_vote=EASY_VOTE, min_per_class=MIN_PER_STAGE, block=512):
    """Returns (keep_idx, new_counts_for_kept, report). Does nothing while len(y) <= cap."""
    y = np.asarray(y)
    n = len(y)
    if n <= cap:
        return np.arange(n), (np.ones(n) if count is None else np.asarray(count, float)), {"changed": False, "n": n}
    target = int(target or cap * 0.9)
    Xn = _l2n(X)
    cnt = np.ones(n) if count is None else np.asarray(count, float).copy()
    prot = np.zeros(n, bool) if protected is None else np.asarray(protected, bool).copy()
    order = np.arange(n) if order is None else np.asarray(order)
    alive = np.ones(n, bool)
    parent = np.arange(n)                              # erased pattern -> who took its count

    # 1. merge near-duplicates (per stage; protected first, then newest, become the keepers)
    merged = 0
    for c in np.unique(y):
        idx = np.where(y == c)[0]
        idx = idx[np.lexsort((-order[idx], ~prot[idx]))]
        keepers = []
        for start in range(0, len(idx), block):
            B = idx[start:start + block]
            for i in B:
                if keepers:
                    K = np.array(keepers)
                    s = Xn[K] @ Xn[i]
                    j = int(np.argmax(s))
                    if s[j] >= dup_sim and not prot[i]:
                        alive[i] = False
                        parent[i] = K[j]
                        merged += 1
                        continue
                keepers.append(i)

    def stage_counts():
        return {c: int((alive & (y == c)).sum()) for c in np.unique(y)}

    def erase(cands, need, rule):
        """Erase candidates in the given order, keep min_per_class, hand counts to nearest same-stage survivor."""
        sc, gone = stage_counts(), 0
        for i in cands:
            if gone >= need:
                break
            if not alive[i] or prot[i] or sc[y[i]] <= min_per_class:
                continue
            same = np.where(alive & (y == y[i]))[0]
            same = same[same != i]
            if len(same) == 0:
                continue
            j = same[int(np.argmax(Xn[same] @ Xn[i]))]
            alive[i] = False
            parent[i] = j
            sc[y[i]] -= 1
            gone += 1
        return gone

    # 2. erase easy patterns (leave-one-out vote of the rest of the memory already >= easy_vote), oldest first
    erased_easy = 0
    for _ in range(3):
        need = int(alive.sum()) - target
        if need <= 0:
            break
        live = np.where(alive)[0]
        logc = np.log(_counts_now(cnt, parent, alive)[live])
        cand = live[~prot[live]]
        easy = []
        for start in range(0, len(cand), block):
            B = cand[start:start + block]
            S = beta * (Xn[B] @ Xn[live].T) + logc
            S[np.arange(len(B)), np.searchsorted(live, B)] = -np.inf      # leave the pattern itself out
            S -= S.max(1, keepdims=True)
            P = np.exp(S)
            P /= P.sum(1, keepdims=True)
            v = (P * (y[live][None, :] == y[B][:, None])).sum(1)
            easy += list(B[v >= easy_vote])
        if not easy:
            break
        easy = sorted(easy, key=lambda i: order[i])                       # oldest first
        got = erase(easy, need, "easy")
        erased_easy += got
        if got == 0:
            break

    # 3. still too big: erase the oldest unprotected patterns
    erased_old = 0
    need = int(alive.sum()) - target
    if need > 0:
        oldest = sorted(np.where(alive & ~prot)[0], key=lambda i: order[i])
        erased_old = erase(oldest, need, "old")

    keep = np.where(alive)[0]
    new_cnt = _counts_now(cnt, parent, alive)[keep]
    rep = {"changed": True, "before": n, "after": int(len(keep)), "merged_duplicates": merged,
           "erased_easy": erased_easy, "erased_oldest": erased_old, "cap": cap,
           "by_stage_after": {str(k): v for k, v in stage_counts().items()},
           "total_weight_before": float(cnt.sum()), "total_weight_after": float(new_cnt.sum())}
    return keep, new_cnt, rep


def _counts_now(cnt, parent, alive):
    """Counts after handing every erased pattern's count to its surviving root."""
    root = parent.copy()
    for _ in range(64):                               # follow chains (a taker may itself have been erased later)
        nxt = root[root]
        if np.array_equal(nxt, root):
            break
        root = nxt
    out = np.zeros(len(cnt))
    np.add.at(out, root, cnt)
    out[~alive] = 0
    out = np.where(alive, np.maximum(out, 1e-9), 1.0)
    return out


def disk_status(path):
    """Free space where the memories live. Learning pauses (the app keeps working) when it gets low."""
    try:
        u = shutil.disk_usage(os.path.abspath(path))
    except OSError:
        return {"ok": True, "free_gb": None, "total_gb": None, "used_pct": None}
    free_gb, total_gb = u.free / 1e9, u.total / 1e9
    ok = u.free / u.total >= DISK_MIN_FREE_FRAC and free_gb >= DISK_MIN_FREE_GB
    return {"ok": ok, "free_gb": round(free_gb, 2), "total_gb": round(total_gb, 2),
            "used_pct": round(100 * (1 - u.free / u.total), 1),
            "message": None if ok else (f"Storage almost full ({free_gb:.1f} GB free): learning is paused, "
                                        "EchinoAI keeps working. Free space or replace the SD card.")}


def dir_size_mb(path):
    tot = 0
    for d, _, fs in os.walk(path):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return round(tot / 1e6, 2)
