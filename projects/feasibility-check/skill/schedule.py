"""Bounded, discrete, nonpreemptive scheduling with unary reservations. Standard library."""
from collections import defaultdict
from itertools import combinations


def integer(value, floor=0):
    if type(value) is not int or value < floor:
        raise ValueError(f"Expected integer >= {floor}, received {value!r}")
    return value


def prepare(steps, calendar, deadline):
    end = integer(deadline, 1)
    names = [s["id"] for s in steps]
    if not names or any(not isinstance(x, str) or not x for x in names) or len(set(names)) != len(names):
        raise ValueError("Unique, nonempty step names required")
    duration = [integer(s["duration"], 1) for s in steps]
    intervals = []
    used = defaultdict(list)
    edges = set()
    for i, s in enumerate(steps):
        if not isinstance(s["uses"], list) or len(set(s["uses"])) != len(s["uses"]):
            raise ValueError("uses must list unique resource names")
        if not isinstance(s["after"], list):
            raise ValueError("after must be a list")
        for p in s["after"]:
            edges.add((names.index(p), i))
        windows = [(integer(s.get("release", 0)), min(end, integer(s.get("due", end))))]
        for key in s["uses"]:
            used[key].append(i)
            provided = calendar[key]
            if not isinstance(provided, list):
                raise ValueError("Missing resource windows")
            spans = []
            for a, b in sorted(provided):
                if integer(a) >= integer(b):
                    raise ValueError("Empty or reversed interval")
                if spans and a <= spans[-1][1]:
                    spans[-1] = (spans[-1][0], max(spans[-1][1], b))
                else:
                    spans.append((a, b))
            windows = [(max(a, c), min(b, d)) for a, b in windows for c, d in spans
                       if min(b, d) - max(a, c) >= duration[i]]
        intervals.append([(a, b-duration[i]) for a, b in windows if b-a >= duration[i]])
    pairs = sorted(set(pair for ids in used.values() for pair in combinations(ids, 2)))
    return names, duration, intervals, edges, pairs


def verify(steps, calendar, deadline, starts):
    names, durations, slots, edges, pairs = prepare(steps, calendar, deadline)
    if set(starts) != set(names):
        return False
    t = [integer(starts[k]) for k in names]
    f = [v + d for v, d in zip(t, durations)]
    return (all(any(a <= t[i] <= b for a, b in choices) for i, choices in enumerate(slots))
            and all(f[i] <= t[j] for i, j in edges)
            and all(f[i] <= t[j] or f[j] <= t[i] for i, j in pairs))


def solve(steps, calendar, deadline, limit=20000):
    """Branch on conflicting resource pairs. Exhaustion proves impossibility within this model."""
    names, d, slots, edges, pairs = prepare(steps, calendar, deadline)
    integer(limit)
    # Even a relaxed schedule cannot fit more work than the union of usable
    # time on an exclusive resource. Count overlaps just once.
    demand = defaultdict(int)
    available = defaultdict(list)
    for i, step in enumerate(steps):
        for resource in step["uses"]:
            demand[resource] += d[i]
            available[resource].extend((a, b + d[i]) for a, b in slots[i])
    for resource, load in demand.items():
        end = 0
        capacity = 0
        for a, b in sorted(available[resource]):
            capacity += max(0, b-max(a, end))
            end = max(end, b)
        if limit and load > capacity:
            return dict(status="infeasible", nodes=0, first_split=None,
                        witness_shortage=dict(resource=resource, need=load, usable_upper_bound=capacity))
    n = len(names)
    def bounds(order):
        incoming = [0]*n
        out = [[] for _ in names]
        for i, j in order:
            incoming[j] += 1
            out[i].append(j)
        todo = [i for i in range(n) if not incoming[i]]
        early = [0]*n
        for i in todo:
            for a, b in slots[i]:
                if early[i] <= b:
                    early[i] = max(a, early[i])
                    break
            else:
                return None
            for j in out[i]:
                early[j] = max(early[j], early[i] + d[i])
                incoming[j] -= 1
                if incoming[j] == 0:
                    todo.append(j)
        if len(todo) != n:
            return None
        late = [deadline]*n
        for i in reversed(todo):
            if out[i]:
                late[i] = min(late[j]-d[i] for j in out[i])
            for a, b in reversed(slots[i]):
                if late[i] >= a:
                    late[i] = min(b, late[i])
                    break
            else:
                return None
            if late[i] < early[i]:
                return None
        return early, late

    queue = [edges]
    visits = 0
    first_conflict = None
    while queue and visits < limit:
        order = queue.pop()
        visits += 1
        bound = bounds(order)
        if bound is None:
            continue
        lo, hi = bound
        split = None
        forced = set()
        for i, j in pairs:
            a = hi[j] - lo[i] - d[i]
            b = hi[i] - lo[j] - d[j]
            if a < 0 and b < 0:
                break
            if a < 0 and (j,i) not in order and lo[j]+d[j] > lo[i]:
                forced.add((j,i))
            if b < 0 and (i,j) not in order and lo[i]+d[i] > lo[j]:
                forced.add((i,j))
            if min(a,b) >= 0 and lo[i]+d[i] > lo[j] and lo[j]+d[j] > lo[i]:
                key = (a+b, min(a,b), i, j)
                if split is None or key < split:
                    split = key
        else:
            if forced:
                queue.append(order | forced)
            elif split:
                _,_,i,j = split
                if first_conflict is None:
                    first_conflict = [names[i], names[j]]
                if lo[i] > lo[j]:
                    i,j = j,i
                queue.extend((order | {(j,i)}, order | {(i,j)}))
            else:
                times = dict(zip(names,lo))
                if not verify(steps, calendar, deadline, times):
                    raise ArithmeticError("Schedule post-check failed")
                return dict(status="witness", starts=times, nodes=visits,
                            finish=max(lo[k]+d[k] for k in range(n)), first_split=first_conflict)
    return dict(status="unresolved" if queue else "infeasible", nodes=visits,
                first_split=first_conflict)

