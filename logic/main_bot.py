import heapq
import math
from contextlib import contextmanager

from game.base import Bot, border, inner_stack, refused_recently, reinforcements, threat, weakest
from game.board import ADJ, CONTINENTS, distance
from game.engine import SETS, best_set, win_prob

from .adjudicator import Judge
from .planner import can_take, plan_alliances, plan_fortify, plan_offense, survivors
from .prover import Prover

GARRISON, RELIABLE, LAST_PRESS = 1.2, 2, 3
GUARD_ODDS, GUARD = 0.85, 1.1


def ends(step):
    return (step[2], step[3]) if step[0] == "press" else (step[1], step[2])


def show(step):
    return f"reinforce {step[1]}" if step[0] == "reinforce" else f"{step[0]} {'->'.join(ends(step))}"


@contextmanager
def placed(game, out):
    for t, k in out.items():
        game.troops[t] += k
    try:
        yield
    finally:
        for t, k in out.items():
            game.troops[t] -= k


@contextmanager
def owning(game, me, ts):
    saved = {t: (game.owner[t], game.troops[t]) for t in ts}
    for t in ts:
        game.owner[t], game.troops[t] = me, 1
    try:
        yield
    finally:
        for t, (q, k) in saved.items():
            game.owner[t], game.troops[t] = q, k


def garrison(shorts, n):
    out = {}
    for cap, k in shorts:
        k = min(k, n)
        if k:
            out[cap], n = k, n - k
    return out, n


class MainBot(Bot):
    label = "main (logic)"

    def __init__(self, me):
        super().__init__(me)
        self.prover, self.judge = Prover(me), Judge(me)
        self.profiles, self.plan, self.moves = {}, [], []
        self.objective, self.stage, self.targets, self.last, self.free = None, None, set(), None, False
        self.wait = self.all_in = self.guarding = False
        self.holding = self.keeper = None

    def observe(self, game, who=None):
        for x, y, r in self.prover.new_violations(game):
            game.note("SP", f"Violated({x},{y},t{r}): known alliance + perceived attack => known violation")
        for x in who or game.opponents(self.me):
            self.profiles[x] = self.judge.profile(game, x, self.prover.violations)
            game.note("SA", self.profiles[x].summary())

    def style(self, x):
        return self.profiles[x].label if x in self.profiles else "unknown"

    def friend(self, x):
        return self.style(x) == "ally"

    def reliable(self, game, x):
        p = self.profiles.get(x)
        boxed = all(game.owner[n] == x or game.allied(x, game.owner[n]) for t in game.territories(x) for n in ADJ[t])
        return (game.allied(self.me, x) and self.friend(x) and (p.trust_levels[0] or 0) >= RELIABLE
                and x not in self.targets and ("break", x) not in self.moves
                and any(not game.allied(x, z) and len(game.territories(z)) > 2 for z in game.opponents(x))
                and not (boxed and game.stalling()))

    def open_to(self, game, x, free):
        return x == self.me or free or not game.allied(self.me, x)

    def only_allies(self, game):
        return not any(self.open_to(game, q, False) for q in game.opponents(self.me))

    def enemies(self, game):
        return {x for x in game.opponents(self.me) if not game.allied(self.me, x)}

    def distances(self, game, goal, passable):
        dist, frontier = {goal: 0}, [goal]
        while frontier:
            nxt = []
            for t in frontier:
                for n in ADJ[t]:
                    if n not in dist and (game.owner[n] == self.me or passable(game.owner[n])):
                        dist[n] = dist[t] + 1
                        nxt.append(n)
            frontier = nxt
        return dist

    def route(self, game, c, free):
        h = game.owner[c]
        dist = self.distances(game, c, lambda x: x == h or self.open_to(game, x, False))
        if free and not any(t in dist for t in game.territories(self.me)):
            dist = self.distances(game, c, lambda x: True)
        return dist

    def choose_objective(self, game, free):
        me, mine, best = self.me, game.territories(self.me), None
        for c in sorted(game.capitals()):
            if game.owner[c] == me or not self.open_to(game, game.owner[c], free):
                continue
            dist = self.route(game, c, free)
            hops = min((dist[t] for t in mine if t in dist), default=None)
            if hops is None:
                continue
            force = max((game.troops[t] - self.keep(game, t, c) for t in ADJ[c] if game.owner[t] == me), default=0)
            cost = (c != game.capital_of[me], 1.5 * game.troops[c] - force + 4 * (hops - 1), c)
            if best is None or cost < best[0]:
                best = (cost, dist)
        return (best[0][2], best[1]) if best else (None, None)

    def aim(self, game):
        me = self.me
        self.free = self.only_allies(game)
        (self.objective, dist), self.stage, self.targets = self.choose_objective(game, self.free), None, set()
        if not self.objective and not self.free:
            self.free = True
            self.objective, dist = self.choose_objective(game, True)
        self.wait = False
        if self.objective:
            self.stage = min((t for t in game.territories(me) if t in dist), key=lambda t: (dist[t], -game.troops[t], t))
            gate = min(n for n in ADJ[self.stage] if dist.get(n) == dist[self.stage] - 1)
            h = game.owner[self.objective]
            at_war = any(z != me and not game.allied(h, z) for z in game.opponents(h))
            self.wait = game.allied(me, h) and not self.strike_ready(game) and not (self.only_allies(game) and at_war)
            self.targets = {x for x in (h, game.owner[gate]) if not game.allied(me, x) or x == h and not self.wait}

    def strike_ready(self, game):
        c, me = self.objective, self.me
        h = game.owner[c]
        for t in game.territories(me):
            if c in ADJ[t] and 2 * (game.troops[t] - self.held(game, t, c)) >= 3 * (game.troops[c] + self.reply(game, c)):
                return True
            for g in ADJ[t]:
                if g in ADJ[c] and game.owner[g] == h:
                    force = game.troops[t] - self.held(game, t, g)
                    if all(2 * (force - int(1.3 * dg) - 2) >= 3 * dc for dg, dc in
                           ((game.troops[g] + self.reply(game, g), game.troops[c]),
                            (game.troops[g], game.troops[c] + self.reply(game, c)))):
                        return True
        return False

    def reply(self, game, t):
        h, me = game.owner[t], self.me
        safe = lambda u: all(game.owner[n] == h or game.owner[n] != me and game.allied(h, game.owner[n])
                             for n in ADJ[u])
        move = max((game.troops[u] - 1 for u in game.territories(h) if u != t and safe(u) and game.connected(h, u, t)),
                   default=0)
        return reinforcements(game, h) + move

    def final(self, game):
        c = self.objective
        return bool(c) and all(game.owner[x] == self.me for x in game.capitals() if x != c)

    def held(self, game, t, taking):
        return 1 if self.final(game) else self.keep(game, t, taking)

    def staging(self, game):
        return self.stage if self.stage and game.owner[self.stage] == self.me else \
            max(game.territories(self.me), key=lambda t: (game.troops[t], t))

    def approach(self, game, cap, taking):
        held = lambda n: 1 if n == taking else game.troops[n]
        cost, todo = {cap: 0}, [(0, cap)]
        while todo:
            c, t = heapq.heappop(todo)
            if c > cost[t]:
                continue
            for n in ADJ[t]:
                if (game.owner[n] == self.me or n == taking) and c + held(n) + 1 < cost.get(n, math.inf):
                    cost[n] = c + held(n) + 1
                    heapq.heappush(todo, (cost[n], n))
        return cost

    def danger(self, game, cap, taking):
        worst, cost = 0, self.approach(game, cap, taking)
        for q in game.opponents(self.me):
            if self.reliable(game, q):
                continue
            extra = reinforcements(game, q)
            for t, c in cost.items():
                stacks = [game.troops[n] - 1 for n in ADJ[t] if game.owner[n] == q and n != taking]
                if stacks:
                    worst = max(worst, sum(stacks) - c + extra)
        return worst

    def garrison_need(self, game, cap, taking=None):
        return int(self.danger(game, cap, taking) / GARRISON) + 1 if game.owner[cap] == self.me else 0

    def short(self, game):
        own = game.capital_of[self.me]
        out = [(c, self.garrison_need(game, c) - game.troops[c]) for c in game.capitals_held(self.me)]
        return sorted([(c, k) for c, k in out if k > 0], key=lambda ck: (ck[0] != own, -ck[1]))

    def guarded(self, game):
        short = self.short(game)
        spare = max((game.troops[t] - 1 for t in game.territories(self.me) if t not in game.capitals()
                     and any(game.connected(self.me, t, c) for c, _ in short)), default=0)
        return sum(k for _, k in short) <= game.income(self.me) + spare

    def pressed(self, game):
        worst = None
        for q in game.opponents(self.me):
            if self.style(q) != "aggressor":
                continue
            extra = reinforcements(game, q)
            for t in game.territories(self.me):
                stacks = [game.troops[n] - 1 for n in ADJ[t] if game.owner[n] == q]
                if stacks and t not in game.capitals():
                    worst = max(worst or (0, "", ""), (sum(stacks) + extra - game.troops[t], t, q))
        return worst if worst and worst[0] > 0 else None

    def keep(self, game, t, taking=None):
        if t in game.capitals():
            return max(1, self.garrison_need(game, t, taking))
        keep, have = 1, game.troops[t]
        for c in game.capitals_held(self.me):
            limit = max(game.troops[c], self.garrison_need(game, c, taking))
            lo, hi = keep, have
            while lo < hi:
                mid = (lo + hi) // 2
                game.troops[t] = mid
                try:
                    ok = self.garrison_need(game, c, taking) <= limit
                finally:
                    game.troops[t] = have
                lo, hi = (lo, mid) if ok else (mid + 1, hi)
            keep = lo
        return keep

    def spare(self, game, t, urgent):
        if t in game.capitals():
            return game.troops[t] - self.keep(game, t)
        if urgent:
            return game.troops[t] - 1
        if all(game.owner[n] == self.me or self.reliable(game, game.owner[n]) for n in ADJ[t]):
            return game.troops[t] - self.keep(game, t)
        return 0

    def guard_short(self, game):
        cap = game.capital_of[self.me]
        k = int(threat(game, self.me, cap) / GUARD) + 1 - game.troops[cap] if game.owner[cap] == self.me else 0
        return [(cap, k)] if k > 0 else []

    def guard_keep(self, game, t, taking):
        return self.keep(game, t, taking) if t == game.capital_of[self.me] else 1

    def guard_target(self, game):
        best = None
        for f in game.territories(self.me):
            for t in ADJ[f]:
                q = game.owner[t]
                if q == self.me or game.allied(self.me, q):
                    continue
                force = game.troops[f] - self.guard_keep(game, f, t)
                if force >= 1 and can_take(game, force, t, GUARD_ODDS):
                    key = (t in game.capitals(), win_prob(force, game.troops[t], t in game.capitals()), -game.troops[t], t)
                    best = max(best or key, key)
        return best[-1] if best else None

    def guard_plan(self, game):
        goal = self.guard_target(game)
        if not goal:
            return [], None
        steps = plan_offense(game, self.me, 0, lambda f, m: self.guard_keep(game, f, m), self.enemies(game), goal,
                             card=False, press=0, odds=GUARD_ODDS)[0]
        return ([s for s in steps if s[0] != "reinforce"][:1] if steps else []), goal

    def guard_place(self, game, n):
        self.guarding = True
        out, left = garrison(self.guard_short(game), n)
        where = weakest(game, self.me)
        if left:
            out[where] = out.get(where, 0) + left
        with placed(game, out):
            self.plan, goal = self.guard_plan(game)
        waiting = f" (waiting on {game.owner[self.objective]})" if self.objective else ""
        game.note("SPECTRA", f"guard{waiting}: reinforce {where}; " + (
            f"attack goal Owns({self.me},{goal}): {show(self.plan[0])}" if self.plan else "no attack at 85%"))
        return out

    def guard_fortify(self, game):
        me, src = self.me, inner_stack(game, self.me)
        if not src:
            return None
        short = [c for c, _ in self.guard_short(game) if c != src and game.connected(me, src, c)]
        dests = [t for t in border(game, me) if game.connected(me, src, t)]
        dest = short[0] if short else weakest(game, me, dests) if dests else None
        if not dest or not plan_fortify([src], [src], dest):
            return None
        return self.certified_move(game, src, dest, game.troops[src] - 1, f"guard fortify goal Covered({dest})")

    def sealed(self, game):
        me, hold = self.me, game.capital_of[self.me]
        if game.owner[hold] != me:
            return None
        for name, (terrs, _) in CONTINENTS.items():
            inside = [t for t in terrs if t != hold]
            if (all(hold in (a, b) for a in terrs for b in ADJ[a] if b not in terrs)
                    and any(game.owner[t] != me for t in inside)
                    and not any(game.allied(me, game.owner[t]) for t in inside)):
                return name, hold, inside
        return None

    def chance(self, game, steps, left, keep):
        acts = [s for s in steps if s[0] != "reinforce"]
        where = next((s[1] for s in steps if s[0] == "reinforce"), ends(acts[0])[0])
        p, force = 1.0, 0
        for s in acts:
            f, t = ends(s)
            force = force - 1 if s[0] == "press" else game.troops[f] + (left if f == where else 0) - keep(f, t)
            p *= win_prob(force, game.troops[t], t in game.capitals())
            force = survivors(game, force, t)
        return p

    def hold_plan(self, game, left, name, hold, inside):
        me = self.me
        foes = [t for t in inside if game.owner[t] != me]
        rivals = {game.owner[t] for t in foes}
        with owning(game, me, foes):
            need = self.keep(game, hold)
        sweep = lambda f, m: need if f == hold else 1
        creep = lambda f, m: self.keep(game, f, m) if f == hold else 1
        far = max(foes, key=lambda t: (distance(hold, t), t))
        near = min(foes, key=lambda t: (distance(hold, t), game.troops[t], t))
        steps = plan_offense(game, me, left, sweep, rivals, far, card=False, press=len(foes) - 1, odds=GUARD_ODDS)[0]
        took = {ends(s)[1] for s in steps or [] if s[0] != "reinforce"}
        p = self.chance(game, steps, left, sweep) if took == set(foes) else 0.0
        self.holding = hold, inside
        if p >= GUARD_ODDS:
            self.keeper, what = sweep, f"take {','.join(sorted(foes, key=lambda t: distance(hold, t)))} at {p:.0%}"
        else:
            steps = plan_offense(game, me, left, creep, rivals, near, card=False, press=0, odds=GUARD_ODDS)[0]
            self.keeper = creep
            what = (f"take {near}" if steps else f"wait, reinforce {hold}") + f" (all of {name} {p:.0%})"
        game.note("SPECTRA", f"hold {hold} seals {name}: keep {need} vs outside threat; {what}")
        if steps:
            return self.adopt(steps)
        self.plan = []
        return hold

    def certified_move(self, game, src, dest, k, goal):
        me = self.me
        game.note("SPECTRA", f"{goal}: fortify {src}->{dest}")
        if not self.prover.permitted_move(game, src, dest, k):
            game.note("SP", f"no proof of PermittedMove({me},{src},{dest}): move dropped")
            return None
        game.note("SP", f"PermittedMove({me},{src},{dest}): path of own territories, {src} keeps {game.troops[src] - k}")
        return src, dest, k

    def begin_turn(self, game):
        me = self.me
        self.plan, self.last, self.moves, self.all_in, self.guarding = [], None, [], False, False
        self.holding = self.keeper = None
        self.observe(game)
        self.aim(game)
        guarded = self.guarded(game)
        striking = bool(self.objective) and self.strike_ready(game)
        relations = {x: dict(allied=game.allied(me, x), refused=refused_recently(game, me, x, 3), trusted=self.friend(x),
                             target=x in self.targets if game.allied(me, x)
                             else striking and game.owner[self.objective] == x)
                     for x in game.opponents(me)}
        steps = plan_alliances(relations, guarded)
        self.moves = steps or []
        waiting = [x for x in sorted(self.targets) if not guarded and game.allied(me, x) and self.friend(x)]
        aim = (f"; objective capital {self.objective} ({game.owner[self.objective]}), "
               + ("an ally: no break until I can take it next turn" if self.wait
                  else "targets " + ",".join(sorted(self.targets)))) if self.objective else "; no capital in reach"
        game.note("SPECTRA", "ally plan: " + (", ".join(f"{a} {p}" for a, p in self.moves) or "no change")
                  + ("" if steps is not None else " (no plan)") + aim
                  + ("; allies' capitals in play (" + ("only allies left" if self.only_allies(game)
                                                         else "no other capital in reach") + ")" if self.free else "")
                  + (f"; garrison before breaking {','.join(waiting)}" if waiting else ""))

    def breaks(self, game):
        return [p for a, p in self.moves if a == "break"]

    def requests(self, game):
        return [p for a, p in self.moves if a == "request"]

    def respond(self, game, q):
        self.observe(game, [q])
        self.aim(game)
        striking = bool(self.objective) and game.owner[self.objective] == q and self.strike_ready(game)
        ok = self.friend(q) and not striking
        game.note(self.me, f"{'accepts' if ok else 'declines'} {q}'s request ({self.style(q)}"
                           f"{', about to strike it' if striking else ''})")
        return ok

    def trade(self, game, forced):
        s = best_set(game.cards[self.me])
        return s if s and (forced or SETS[s] >= 6 or self.short(game)) else None

    def adopt(self, steps):
        self.plan = [s for s in steps if s[0] != "reinforce"]
        return next((s[1] for s in steps if s[0] == "reinforce"), ends(self.plan[0])[0])

    def place(self, game, n):
        me = self.me
        if self.final(game):
            steps, goal = plan_offense(game, me, n, lambda f, m: 1, self.enemies(game), self.objective, card=False,
                                       press=LAST_PRESS)
            if steps:
                where, self.all_in = self.adopt(steps), True
                game.note("SPECTRA", f"offense goal Owns({me},{goal}) [last capital, all in]: "
                          + ", ".join(show(s) for s in steps))
                return {where: n}
        hold = self.sealed(game)
        if self.wait and not hold:
            return self.guard_place(game, n)
        out, left = garrison(self.short(game), n)
        with placed(game, out):
            steps, goal = (None, None) if self.wait else plan_offense(
                game, me, left, lambda f, m: self.keep(game, f, m), self.enemies(game), self.objective, card=not hold)
            where = self.hold_plan(game, left, *hold) if hold and not steps else None
        if where:
            pass
        elif steps:
            where = self.adopt(steps)
            kind = " [capital]" if goal in game.capitals() else " [card]"
            game.note("SPECTRA", f"offense goal Owns({me},{goal}){kind}: " + ", ".join(show(s) for s in steps))
        elif (hot := self.pressed(game)):
            where = hot[1]
            game.note("SPECTRA", f"offense: no plan this turn; reinforce {where} against aggressor {hot[2]}")
        else:
            where = self.staging(game)
            game.note("SPECTRA", f"offense: no plan this turn; build up on {where}")
        if left:
            out[where] = out.get(where, 0) + left
        return out

    def place_bonus(self, game, n):
        short = self.short(game)
        if short:
            return {short[0][0]: n}
        src = ends(self.plan[0])[0] if self.plan else None
        return {src if src and game.owner[src] == self.me else self.staging(game): n}

    def next_attack(self, game):
        me = self.me
        if self.last and game.owner[self.last] != me:
            self.plan = []
        if self.guarding and not self.plan and self.last and game.stalling():
            self.plan = self.guard_plan(game)[0]
        while self.plan:
            src, dst = ends(self.plan.pop(0))
            if game.owner[src] != me or game.owner[dst] == me:
                break
            held = (1 if self.all_in else self.keeper(src, dst) if self.holding
                    else self.guard_keep(game, src, dst) if self.guarding else self.keep(game, src, dst))
            commit = game.troops[src] - held
            if not can_take(game, commit, dst, GUARD_ODDS if self.guarding or self.holding else None):
                game.note(me, f"drops {src}->{dst}: {commit}v{game.troops[dst]} is no longer good enough")
                break
            if not self.prover.permitted_attack(game, src, dst, commit):
                game.note("SP", f"no proof of Permitted({me},{src},{dst}): attack dropped")
                break
            cap = f", capital {commit}>=1.5x{game.troops[dst]}" if dst in game.capitals() else ""
            game.note("SP", f"Permitted({me},{src},{dst}): adjacent, {game.owner[dst]} not allied, "
                            f"{src} keeps {game.troops[src] - commit}{cap}")
            self.last = dst
            return src, dst, commit
        self.plan = []
        return None

    def fortify(self, game):
        me = self.me
        if self.guarding:
            return self.guard_fortify(game)
        if self.holding:
            hold, inside = self.holding
            src = max((t for t in inside if game.troops[t] > 1 and game.connected(me, t, hold)),
                      key=lambda t: (game.troops[t], t), default=None)
            if src and plan_fortify([src], [src], hold):
                return self.certified_move(game, src, hold, game.troops[src] - 1, f"hold fortify goal Covered({hold})")
        short = self.short(game)
        goals = [(c, k, "") for c, k in short]
        if (hot := self.pressed(game)):
            goals.append((hot[1], hot[0], f" against aggressor {hot[2]}"))
        goals.append((self.holding[0] if self.holding else self.staging(game), None, ""))
        for dest, need, why in goals:
            urgent = dest in dict(short)
            spares = {t: k for t in game.territories(me) if t != dest and (k := self.spare(game, t, urgent)) > 0}
            linked = [t for t in spares if game.connected(me, t, dest)]
            if linked:
                break
        else:
            if short:
                game.note("SPECTRA", f"fortify: no spare troops can reach {short[0][0]}")
            return None
        top = max(spares[t] for t in linked)
        candidates = [t for t, k in spares.items() if 2 * k >= top]
        steps = plan_fortify(candidates, [t for t in candidates if t in linked], dest)
        if not steps:
            game.note("SPECTRA", f"fortify: no plan to cover {dest}")
            return None
        src = steps[0][1]
        k = spares[src] if need is None else min(spares[src], need)
        return self.certified_move(game, src, dest, k, f"fortify goal Covered({dest}){why}")
