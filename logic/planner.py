from game.board import ADJ, distance
from game.engine import CAPITAL_DEFENSE, DEFENSE, win_prob

from .gateway import plan as spectra

CARD_ODDS = 0.75

ALLY_ACTIONS = """
 (define-action request [?p] {:preconditions [(Unallied ?p) (Trusted ?p) (NotTarget ?p)]
                              :additions [(Allied ?p)] :deletions [(Unallied ?p)]})
 (define-action break [?p] {:preconditions [(Allied ?p) (or (Untrusted ?p) (and (Target ?p) (Guarded)))]
                            :additions [(Unallied ?p)] :deletions [(Allied ?p)]})"""

OFFENSE_ACTIONS = """
 (define-action reinforce [?t] {{:preconditions [(Front ?t) (Reserves)] :additions [(Boosted ?t)] :deletions [(Reserves)]}})
 (define-action attack [?f ?t ?p] {{:preconditions [(Fresh ?f) (Ready ?f ?t) (Owns ?p ?t) (Enemy ?p)]
   :additions [(Owns {me} ?t) (Took ?t ?f)] :deletions [(Owns ?p ?t) (Fresh ?f)]}})
 (define-action strike [?f ?t ?p] {{:preconditions [(Fresh ?f) (Boosted ?f) (ReadyBoosted ?f ?t) (Owns ?p ?t) (Enemy ?p)]
   :additions [(Owns {me} ?t) (Took ?t ?f)] :deletions [(Owns ?p ?t) (Fresh ?f) (Boosted ?f)]}})
 (define-action press [?s ?f ?t ?p] {{:preconditions [(Took ?f ?s) (Follow ?s ?f ?t) (Owns ?p ?t) (Enemy ?p)]
   :additions [(Owns {me} ?t) (Took ?t ?f)] :deletions [(Owns ?p ?t) (Took ?f ?s)]}})"""

FORTIFY_ACTIONS = """
 (define-action fortify [?a ?b] {:preconditions [(Spare ?a) (Needs ?b) (Linked ?a ?b)]
                                 :additions [(Covered ?b)] :deletions [(Spare ?a)]})"""


def problem(name, actions, start, goal):
    return (f'{{:name "{name}" :background [] :actions [{actions}]\n :start [{" ".join(sorted(start))}]\n'
            f' :goal [{" ".join(goal)}]}}')


def upper(step):
    return (step[0],) + tuple(s.upper() for s in step[1:])


def plan_alliances(relations, guarded):
    start, goal = ["(Guarded)" if guarded else "(Exposed)"], []
    for x, r in relations.items():
        p = x.lower()
        start += [f"({'Allied' if r['allied'] else 'Unallied'} {p})", f"({'Trusted' if r['trusted'] else 'Untrusted'} {p})",
                  f"({'Target' if r['target'] else 'NotTarget'} {p})"]
        if r["refused"]:
            start.append(f"(Refused {p})")
        goal += [f"(or (Allied {p}) (Untrusted {p}) (Target {p}) (Refused {p}))",
                 f"(or (Unallied {p}) (and (Trusted {p}) (or (NotTarget {p}) (Exposed))))"]
    steps = spectra(problem("alliances", ALLY_ACTIONS, start, goal), len(relations))
    return None if steps is None else [upper(s) for s in steps]


def can_take(game, force, t, odds):
    if t in game.capitals():
        return 2 * force >= 3 * game.troops[t] and (odds is None or win_prob(force, game.troops[t], True) >= odds)
    return win_prob(force, game.troops[t], False) >= (CARD_ODDS if odds is None else odds)


def survivors(game, force, t):
    return force - int((CAPITAL_DEFENSE if t in game.capitals() else DEFENSE) * game.troops[t] + 0.5)


def readiness(game, me, reserves, keep, enemies, press, odds):
    ready, boosted, follow = set(), set(), set()

    def extend(s, f, left, seen, depth):
        for t in ADJ[f]:
            if t not in seen and game.owner[t] in enemies and can_take(game, left, t, odds):
                follow.add((s, f, t))
                if depth > 1:
                    extend(f, t, survivors(game, left, t) - 1, seen | {t}, depth - 1)
    for f in game.territories(me):
        for m in ADJ[f]:
            if game.owner[m] not in enemies:
                continue
            avail = game.troops[f] - keep(f, m)
            if can_take(game, avail, m, odds):
                ready.add((f, m))
            elif reserves and can_take(game, avail + reserves, m, odds):
                boosted.add((f, m))
            else:
                continue
            if press:
                extend(f, m, survivors(game, avail + reserves, m) - 1, {f, m}, press)
    return ready, boosted, follow


def offense_problem(game, me, goal, ready, boosted, follow, reserves):
    owner = lambda t: game.owner[t].lower()
    chain, grew = set(), True
    while grew:
        heads = {(s, f) for s, f, _ in chain}
        new = {(s, f, t) for s, f, t in follow if t == goal or (f, t) in heads} - chain
        chain, grew = chain | new, bool(new)
    links = {(s, f) for s, f, _ in chain}
    start = {f"(Owns {owner(goal)} {goal.lower()})", f"(Enemy {owner(goal)})"}
    for f, m in sorted(ready | boosted):
        if m == goal or (f, m) in links:
            fl, ml = f.lower(), m.lower()
            start |= {f"(Front {fl})", f"(Fresh {fl})", f"(Owns {owner(m)} {ml})", f"(Enemy {owner(m)})",
                      f"({'Ready' if (f, m) in ready else 'ReadyBoosted'} {fl} {ml})"}
    for s, f, t in sorted(chain):
        start |= {f"(Follow {s.lower()} {f.lower()} {t.lower()})", f"(Owns {owner(t)} {t.lower()})",
                  f"(Enemy {owner(t)})"}
    if reserves:
        start.add("(Reserves)")
    return problem("offense", OFFENSE_ACTIONS.format(me=me.lower()), start, [f"(Owns {me.lower()} {goal.lower()})"])


def plan_offense(game, me, reserves, keep, enemies, objective, card=True, press=1, odds=None):
    ready, boosted, follow = readiness(game, me, reserves, keep, enemies, press, odds)
    first = {t for _, t in ready | boosted}
    goals = [objective] if objective in first | {t for _, _, t in follow} else []
    near = sorted(first - {objective},
                  key=lambda t: (game.troops[t] + (2 * distance(t, objective) if objective else 0), t))
    for goal in goals + (near[:1] if card else []):
        steps = spectra(offense_problem(game, me, goal, ready, boosted, follow, reserves), 2 + press)
        if steps:
            return [upper(s) for s in steps], goal
    return None, None


def plan_fortify(spare, linked, dest):
    start = [f"(Spare {a.lower()})" for a in spare] + [f"(Linked {a.lower()} {dest.lower()})" for a in linked]
    steps = spectra(problem("fortify", FORTIFY_ACTIONS, start + [f"(Needs {dest.lower()})"],
                            [f"(Covered {dest.lower()})"]), 1)
    return [upper(s) for s in steps] if steps else None
