from game.board import ADJ
from game.engine import win_prob

from .base import Bot, border, estranged, inner_stack, neighbours_of, refused_recently, threat, violators_of, weakest

BOLD = 0.5


def duel(game, me):
    return len(game.opponents(me)) < 2


class Persona(Bot):
    attack_odds, max_attacks, guard = 0.7, 1, 1.5

    def __init__(self, me):
        super().__init__(me)
        self.attacks_made, self.odds = 0, self.attack_odds

    def begin_turn(self, game):
        self.attacks_made = 0
        self.odds = game.rng.uniform(BOLD, self.attack_odds) if game.stalling() else self.attack_odds

    def shunned(self, game):
        return violators_of(game, self.me) | estranged(game, self.me, 3)

    def respond(self, game, q):
        return not duel(game, self.me) and q not in self.shunned(game)

    def truce_candidates(self, game):
        me, bad = self.me, self.shunned(game)
        return [q for q in neighbours_of(game, me) if not game.allied(me, q) and q not in bad
                and not refused_recently(game, me, q, 3) and not duel(game, me)]

    def breaks(self, game):
        me, allies, rivals = self.me, game.allies_of(self.me), game.opponents(self.me)
        only = len(rivals) <= 2 and all(game.allied(me, q) for q in rivals)
        boxed = all(game.owner[n] == me or game.allied(me, game.owner[n]) for t in game.territories(me) for n in ADJ[t])
        if not allies or not (only or boxed and game.stalling()):
            return []
        return [max(allies, key=lambda q: (self.best_odds(game, q), q))]

    def best_odds(self, game, q):
        return max((win_prob(game.troops[s] - self.keep(game, s), game.troops[d], d in game.capitals())
                    for s in game.territories(self.me) for d in ADJ[s] if game.owner[d] == q), default=0.0)

    def keep(self, game, t):
        if t == game.capital_of[self.me]:
            return max(1, int(threat(game, self.me, t) / self.guard) + 1)
        return 1

    def prospects(self, game, src, extra=0):
        commit = game.troops[src] + extra - self.keep(game, src)
        return [(win_prob(commit, game.troops[d], d in game.capitals()), d, commit) for d in ADJ[src]
                if game.owner[d] != self.me and not game.allied(self.me, game.owner[d])]

    def next_attack(self, game):
        if self.attacks_made >= self.max_attacks and not game.stalling():
            return None
        best = max(((dst in game.capitals(), odds, -game.troops[dst], src, dst, commit)
                    for src in game.territories(self.me) if game.troops[src] - self.keep(game, src) >= 1
                    for odds, dst, commit in self.prospects(game, src) if odds >= self.odds), default=None)
        if best is None:
            return None
        self.attacks_made += 1
        return best[3:]

    def place(self, game, n):
        out, cap = {}, game.capital_of[self.me]
        if game.owner[cap] == self.me:
            k = max(0, min(n, self.keep(game, cap) - game.troops[cap]))
            if k:
                out[cap], n = k, n - k
        if n:
            t = self.front(game, n)
            out[t] = out.get(t, 0) + n
        return out

    def front(self, game, n):
        best = max(((odds, commit / game.troops[d], src) for src in game.territories(self.me)
                    for odds, d, commit in self.prospects(game, src, n)), default=None)
        return best[2] if best else weakest(game, self.me)

    def fortify(self, game):
        me, src = self.me, inner_stack(game, self.me)
        dests = [t for t in border(game, me) if game.connected(me, src, t)] if src else []
        return (src, self.fortify_target(game, dests), game.troops[src] - 1) if dests else None

    def fortify_target(self, game, dests):
        t = self.front(game, 0)
        return t if t in dests else weakest(game, self.me, dests)


class Aggressive(Persona):
    label = "aggressive/opportunistic"
    attack_odds, max_attacks, guard = 0.6, 4, 2.5

    def respond(self, game, q):
        mine = sum(game.troops[t] for t in game.territories(self.me))
        theirs = sum(game.troops[t] for t in game.territories(q))
        return (not duel(game, self.me) and q not in self.shunned(game)
                and (q not in neighbours_of(game, self.me) or 2 * theirs > 3 * mine))

    def breaks(self, game):
        worth = [q for q in game.allies_of(self.me) if self.best_odds(game, q) >= 0.75]
        return worth or super().breaks(game)


class Turtle(Persona):
    label = "defensive/turtle"
    attack_odds, max_attacks, guard = 0.85, 1, 1.1

    def requests(self, game):
        mine = game.territories(self.me)
        return [q for q in self.truce_candidates(game)
                if any(game.owner[n] == q and game.troops[n] > game.troops[t] for t in mine for n in ADJ[t])]

    def front(self, game, n):
        return weakest(game, self.me)

    def fortify_target(self, game, dests):
        cap = game.capital_of[self.me]
        return cap if cap in dests and game.troops[cap] < self.keep(game, cap) else weakest(game, self.me, dests)


class Diplomat(Persona):
    label = "diplomatic/alliance-respecting"
    attack_odds, max_attacks, guard = 0.75, 1, 1.5

    def requests(self, game):
        return self.truce_candidates(game)
