from game.board import ADJ

from .gateway import prove

PERMIT_ATTACK = ("(forall [?a ?f ?t ?p] (if (and (Owns ?a ?f) (Owns ?p ?t) (Adj ?f ?t) (not (Allied ?a ?p)) "
                 "(LeavesOne ?f) (or (not (Capital ?t)) (CapitalOdds ?f ?t))) (Permitted ?a ?f ?t)))")
PATH_BASE = "(forall [?x ?y] (if (Link ?x ?y) (Path ?x ?y)))"
PATH_STEP = "(forall [?x ?y ?z] (if (and (Link ?x ?y) (Path ?y ?z)) (Path ?x ?z)))"
PERMIT_MOVE = ("(forall [?a ?x ?y] (if (and (Owns ?a ?x) (Owns ?a ?y) (Path ?x ?y) (LeavesOne ?x)) "
               "(PermittedMove ?a ?x ?y)))")
VIOLATION = ("(Common! now (forall [?x ?y ?t] (if (and (Allied ?x ?y ?t) (Attacks ?x ?y ?t)) "
             "(Violated ?x ?y ?t))))")


def literal(formula, truth):
    return formula if truth else f"(not {formula})"


class Prover:
    def __init__(self, me):
        self.me, self.a = me, me.lower()
        self.seen = 0
        self.violations = set()

    def new_violations(self, game):
        new = []
        for e in game.events[self.seen:]:
            if e.kind == "attack" and e.data["violation"]:
                x, y, t = e.actor.lower(), e.target.lower(), f"t{e.round}"
                facts = [VIOLATION, f"(Knows! {self.a} now (Allied {x} {y} {t}))",
                         f"(Perceives! {self.a} now (Attacks {x} {y} {t}))"]
                if prove(facts, f"(Knows! {self.a} now (Violated {x} {y} {t}))"):
                    self.violations.add((e.actor, e.target, e.round))
                    new.append((e.actor, e.target, e.round))
        self.seen = len(game.events)
        return new

    def permitted_attack(self, game, src, dst, commit):
        a, f, t, p = self.a, src.lower(), dst.lower(), game.owner[dst].lower()
        facts = [PERMIT_ATTACK, f"(Owns {game.owner[src].lower()} {f})", f"(Owns {p} {t})",
                 literal(f"(Allied {a} {p})", game.allied(self.me, game.owner[dst])),
                 literal(f"(LeavesOne {f})", game.troops[src] - commit >= 1),
                 literal(f"(Capital {t})", dst in game.capitals()),
                 literal(f"(CapitalOdds {f} {t})", 2 * commit >= 3 * game.troops[dst])]
        if dst in ADJ[src]:
            facts.append(f"(Adj {f} {t})")
        return prove(facts, f"(Permitted {a} {f} {t})") is not None

    def permitted_move(self, game, src, dst, k):
        a, x, y = self.a, src.lower(), dst.lower()
        links = [f"(Link {u.lower()} {v.lower()})" for u in game.territories(self.me) for v in ADJ[u]
                 if game.owner[v] == self.me]
        facts = [PATH_BASE, PATH_STEP, PERMIT_MOVE, f"(Owns {game.owner[src].lower()} {x})",
                 f"(Owns {game.owner[dst].lower()} {y})",
                 literal(f"(LeavesOne {x})", game.troops[src] - k >= 1)] + links
        return prove(facts, f"(PermittedMove {a} {x} {y})") is not None
