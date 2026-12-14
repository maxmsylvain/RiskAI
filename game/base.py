from game.board import ADJ
from game.engine import SETS, best_set


class Bot:
    def __init__(self, me):
        self.me = me

    def choose_capital(self, game):
        return max(game.territories(self.me), key=lambda t: (capital_score(game, self.me, t), t))

    def requests(self, game):
        return []

    def trade(self, game, forced):
        return best_set(game.cards[self.me])

    def place_bonus(self, game, n):
        return self.place(game, n)


def capital_score(game, p, t):
    friendly = sum(game.owner[n] == p for n in ADJ[t])
    rival_capitals = sum(n in game.capitals() for n in ADJ[t])
    return game.troops[t] + 2 * (3 - len(ADJ[t])) + friendly - 2 * rival_capitals


def threat(game, me, t):
    best = 0
    for q in game.opponents(me):
        stacks = [game.troops[n] - 1 for n in ADJ[t] if game.owner[n] == q]
        if stacks and not game.allied(me, q):
            best = max(best, sum(stacks) + game.income(q))
    return best


def reinforcements(game, q):
    s = best_set(game.cards[q])
    return game.income(q) + (SETS[s] if s else 0)


def border(game, me):
    return [t for t in game.territories(me) if any(game.owner[n] != me for n in ADJ[t])]


def weakest(game, me, ts=None):
    return max(ts or border(game, me) or game.territories(me), key=lambda t: (threat(game, me, t) - game.troops[t], t))


def inner_stack(game, me):
    inner = [t for t in game.territories(me) if game.troops[t] > 1 and all(game.owner[n] == me for n in ADJ[t])]
    return max(inner, key=lambda t: (game.troops[t], t)) if inner else None


def neighbours_of(game, me):
    return sorted({game.owner[n] for t in game.territories(me) for n in ADJ[t]} - {me})


def refused_recently(game, me, q, rounds):
    return any(e.kind == "request" and e.actor == me and e.target == q and not e.data["accepted"]
               and e.round > game.round - rounds for e in game.events)


def violators_of(game, me):
    return {e.actor for e in game.events if e.kind == "attack" and e.target == me and e.data["violation"]}


def estranged(game, me, rounds):
    return {e.actor if e.target == me else e.target for e in game.events
            if e.kind == "break" and me in (e.actor, e.target) and e.round > game.round - rounds}
