"""Bounded research algorithms; observations do not certify unsampled regions."""
from fractions import Fraction


def scan(evaluate, lo, hi, samples, target, relation='ge'):
    xs = sorted({lo + (hi - lo) * i // (samples - 1) for i in range(samples)})
    values = [(x, evaluate(x)) for x in xs]
    valid = all(y is not None for _, y in values)
    ys = [y for _, y in values if y is not None]
    mono = valid and (ys == sorted(ys) or ys == sorted(ys, reverse=True))
    meets = lambda y: y >= target if relation == 'ge' else y <= target
    transitions = [(a[0], b[0]) for a, b in zip(values, values[1:])
                   if a[1] is not None and b[1] is not None and meets(a[1]) != meets(b[1])]
    return {'points': values, 'monotone_sampled': mono, 'transitions': transitions,
            'failed': not valid, 'feasible_samples': [x for x, y in values if y is not None and meets(y)]}


def bisect(evaluate, lo, hi, target, relation='ge', tolerance=1, max_steps=32):
    """Conditional on caller establishing monotonicity on the entire bracket."""
    meets = lambda y: y >= target if relation == 'ge' else y <= target
    left, right = evaluate(lo), evaluate(hi)
    if left is None or right is None:
        return {'status': 'failed', 'candidate': None}
    if meets(left) == meets(right):
        return {'status': 'unbracketed', 'candidate': None}
    for _ in range(max_steps):
        if hi - lo <= tolerance:
            break
        mid = (lo + hi) // 2
        y = evaluate(mid)
        if y is None:
            return {'status': 'failed', 'candidate': None}
        if meets(y) == meets(left):
            lo, left = mid, y
        else:
            hi, right = mid, y
    if hi - lo > tolerance:
        return {'status': 'budget_exhausted', 'candidate': None, 'bracket': [lo, hi]}
    candidate = lo if meets(left) else hi
    check = evaluate(candidate, fresh=True)
    if check is None or not meets(check):
        return {'status': 'verification_failed', 'candidate': None, 'bracket': [lo, hi]}
    return {'status': 'conditional_candidate', 'candidate': candidate, 'verified_value': check,
            'bracket': [lo, hi]}
