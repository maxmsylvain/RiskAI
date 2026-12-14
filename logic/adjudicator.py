import contextlib
import io
import os
import sys
import types
import warnings

from game.engine import win_prob

from . import gateway


def _sa_prove(assumptions, goal):
    out = gateway.prove(list(assumptions), goal)
    return "FAILED" if out is None else out


sys.modules["interface"] = types.SimpleNamespace(prove=_sa_prove)
_SA = os.path.join(os.path.dirname(gateway.SPECTRA), "ShadowAdjudicator", "adjudicator")
if _SA not in sys.path:
    sys.path.append(_SA)

warnings.filterwarnings("ignore", category=SyntaxWarning)
with contextlib.redirect_stdout(io.StringIO()):
    import utils as _sa_utils
    from adjudicator import adjudicate as _sa_adjudicate
    from argument_constructor import DEFAULT_CONSTRUCTORS, DEFAULT_EXPANDERS, construct_argument
    from formula.Parser import parse_fstring, parse_list
    from formula.SFBelief import SFBelief
_sa_utils.ENABLE_COLOR_OUTPUT = False


def _split(sexpr):
    items, depth, cur = [], 0, ""
    for ch in sexpr.strip()[1:-1]:
        depth += (ch == "(") - (ch == ")")
        if ch == " " and depth == 0:
            if cur:
                items.append(cur)
            cur = ""
        else:
            cur += ch
    return items + ([cur] if cur else [])


def _level_cap(premises, formula):
    support, implications, caps = {}, [], []
    for p in premises:
        items = _split(p)
        head = items[0]
        if head == "Perceives!":
            support[items[3]] = max(support.get(items[3], 0), 4)
        elif head.startswith("Believes!") and head != "Believes!":
            k, f = int(head.split("!")[1]), items[3]
            if f.startswith("(implies"):
                _, antecedent, consequent = _split(f)
                implications.append((k, antecedent, consequent))
            else:
                support[f] = max(support.get(f, 0), k)
        elif head == "Says!" and items[4] == formula:
            caps.append(1)
    caps += [min(k, support.get(a, 0)) for k, a, c in implications if c == formula]
    return max([c for c in caps if c > 0], default=0)


def strongest_argument(me, premises, formula):
    for level in range(_level_cap(premises, formula), 0, -1):
        base = parse_list(list(premises))
        with contextlib.redirect_stdout(io.StringIO()):
            found = construct_argument(base, parse_fstring(f"(Believes!{level} {me} t1 {formula})"),
                                       DEFAULT_EXPANDERS, DEFAULT_CONSTRUCTORS)
        if found is not None:
            return level, found
    return None


def adjudicate(me, pro_premises, pro_formula, con_premises, con_formula, status_quo):
    pro = strongest_argument(me, pro_premises, pro_formula) if pro_premises else None
    con = strongest_argument(me, con_premises, con_formula) if con_premises else None
    levels = (pro[0] if pro else 0, con[0] if con else 0)
    if not pro and not con:
        return status_quo, *levels
    sides = sorted([s for s in (pro, con) if s], key=lambda s: (s is pro) != status_quo)
    winner = _sa_adjudicate([SFBelief.from_args(b.agent, b.time, b.formula, lv, b.justification) for lv, b in sides])
    return bool(pro) and str(winner.formula) == str(pro[1].formula), *levels


def evidence(game, me, x, violations):
    turns = [e for e in game.events if e.kind == "turn_end" and e.actor == x]
    calm = [e for e in turns if not e.data.get("stalling")]
    stall = {e.round for e in turns if e.data.get("stalling")}
    recent = calm[-6:]
    attacks = [e for e in game.events if e.kind == "attack" and e.actor == x and e.round not in stall]
    proved = [v for v in violations if v[0] == x]
    return {
        "risky": sum(win_prob(e.data["commit"], e.data["defenders"], e.data["capital"]) < 0.75 for e in attacks),
        "waves": sum(e.data["attacks"] >= 2 for e in calm),
        "asks": sum(e.kind == "request" and e.actor == x for e in game.events),
        "accepts": sum(e.kind == "request" and e.target == x and e.data["accepted"] for e in game.events),
        "kept": sum(bool(e.data["allies"]) and not e.data["violated"] for e in turns),
        "violations": len(proved),
        "violated_me": any(v[1] == me for v in proved),
        "breaks": sum(e.kind == "break" and e.actor == x for e in game.events),
        "turns": len(recent),
        "rate": sum(e.data["attacks"] for e in recent) / len(recent) if recent else 0.0,
        "attacked_me": any(e.kind == "attack" and e.actor == x and e.target == me and e.round >= game.round - 1
                           for e in game.events),
    }


def _rule(me, k, fact, conclusion):
    return [f"(Perceives! {me} t1 {fact})", f"(Believes!{k} {me} t1 (implies {fact} {conclusion}))"]


def trust_premises(me, x, ev):
    pro, con, yes, no = [], [], f"(Trustworthy {x})", f"(not (Trustworthy {x}))"
    if ev["asks"] or ev["accepts"]:
        pro.append(f"(Says! {x} {me} t0 {yes})")
    if ev["kept"]:
        pro += _rule(me, 1 if ev["violations"] else 3 if ev["kept"] >= 6 else 2 if ev["kept"] >= 3 else 1,
                     f"(KeepsAlliances {x})", yes)
    if ev["violations"]:
        con += _rule(me, 4 if ev["violated_me"] or ev["violations"] >= 2 else 3, f"(ViolatedAlliance {x})", no)
    if ev["breaks"]:
        con += _rule(me, 1, f"(BrokeAlliance {x})", no)
    return pro, con


def aggression_premises(me, x, ev):
    pro, con, yes, no = [], [], f"(Aggressive {x})", f"(not (Aggressive {x}))"
    rate, n = ev["rate"], ev["turns"]
    if n >= 2 and rate >= 1.3:
        pro += _rule(me, 3 if rate >= 2.5 and n >= 4 else 2 if rate >= 1.8 and n >= 3 else 1, f"(AttacksOften {x})", yes)
    if ev["risky"] >= 2:
        pro += _rule(me, 3 if ev["risky"] >= 5 else 2 if ev["risky"] >= 3 else 1, f"(TakesRisks {x})", yes)
    if ev["waves"]:
        pro += _rule(me, 3 if ev["waves"] >= 2 else 2, f"(AttacksInWaves {x})", yes)
    if ev["attacked_me"]:
        pro += _rule(me, 1, f"(AttackedMe {x})", yes)
    if n >= 2 and rate <= 0.6:
        con += _rule(me, 3 if rate <= 0.15 and n >= 4 else 2 if rate <= 0.35 and n >= 3 else 1, f"(RarelyAttacks {x})", no)
    if ev["asks"]:
        con.append(f"(Says! {x} {me} t0 {no})")
    return pro, con


class Profile:
    def __init__(self, x, trust, aggression, violations, asks):
        self.x = x
        (self.trusted, *self.trust_levels), (self.aggressive, *self.aggr_levels) = trust, aggression
        if not self.trusted and violations:
            self.label = "traitor"
        elif self.aggressive:
            self.label = "aggressor"
        elif self.trusted and asks:
            self.label = "ally"
        else:
            self.label = "unknown"

    def summary(self):
        def side(levels, verdict):
            pro, con = (f"L{lv}" if lv else "-" for lv in levels)
            return f"{pro} vs {con} {'YES' if verdict else 'no'}"
        aloof = " (never asked for an alliance)" if self.label == "unknown" and self.trusted else ""
        return (f"{self.x}: trustworthy? {side(self.trust_levels, self.trusted)} | "
                f"aggressive? {side(self.aggr_levels, self.aggressive)} => {self.label}{aloof}")


class Judge:
    def __init__(self, me):
        self.me, self.a = me, me.lower()
        self.last = {}

    def profile(self, game, x, violations):
        ev, a, y = evidence(game, self.me, x, violations), self.a, x.lower()
        prev = self.last.get(x)
        trust = adjudicate(a, *_with(trust_premises(a, y, ev), f"(Trustworthy {y})"),
                           status_quo=prev.trusted if prev else False)
        aggression = adjudicate(a, *_with(aggression_premises(a, y, ev), f"(Aggressive {y})"),
                                status_quo=prev.aggressive if prev else False)
        self.last[x] = Profile(x, trust, aggression, ev["violations"], ev["asks"])
        return self.last[x]


def _with(sides, formula):
    pro, con = sides
    return pro, formula, con, f"(not {formula})"
