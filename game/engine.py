import math
import random
from collections import Counter
from dataclasses import dataclass, field

from .board import ADJ, CONTINENTS, TERRITORIES, render

START_TROOPS, HAND_LIMIT, MAX_ATTACKS = 25, 5, 25
CARD_TYPES = ("S", "H", "C")
SETS = {("S", "S", "S"): 4, ("H", "H", "H"): 6, ("C", "C", "C"): 8, ("S", "H", "C"): 10}
SPREAD, CLAMP = 0.30, 2.0
DEFENSE, CAPITAL_DEFENSE = 0.95, 1.25
STALL, UNREST_MAX = 10, 3


def battle(rng, attackers, defenders, capital):
    k = CAPITAL_DEFENSE if capital else DEFENSE
    f = 1 + SPREAD * max(-CLAMP, min(CLAMP, rng.gauss(0, 1)))
    if attackers * f > k * defenders:
        return True, min(attackers - 1, int(k * defenders / f + 0.5)), defenders
    return False, attackers, min(defenders - 1, int(attackers * f / k + 0.5))


def win_prob(attackers, defenders, capital):
    if attackers <= 0:
        return 0.0
    z = ((CAPITAL_DEFENSE if capital else DEFENSE) * defenders / attackers - 1) / SPREAD
    return 1.0 if z < -CLAMP else 0.0 if z >= CLAMP else 0.5 * math.erfc(z / math.sqrt(2))


def best_set(hand):
    have = Counter(hand)
    return max((s for s in SETS if not Counter(s) - have), key=SETS.get, default=None)


@dataclass
class Event:
    round: int
    kind: str
    actor: str
    target: str = None
    data: dict = field(default_factory=dict)


class Game:
    def __init__(self, bots, seed, max_rounds):
        self.bots, self.players = bots, list(bots)
        self.rng = random.Random(seed)
        self.max_rounds = max_rounds
        self.owner, self.troops, self.capital_of = {}, {}, {}
        self.cards = {p: [] for p in self.players}
        self.allies, self.breaking = set(), {}
        self.alive = list(self.players)
        self.order, self.events, self.notes, self.pending = [], [], [], []
        self.round, self.winner, self._violations = 0, None, 0
        self.record, self.progress = 1, 0

    def territories(self, p):
        return [t for t in TERRITORIES if self.owner[t] == p]

    def capitals(self):
        return set(self.capital_of.values())

    def capitals_held(self, p):
        return sorted(c for c in self.capitals() if self.owner[c] == p)

    def allied(self, p, q):
        return frozenset((p, q)) in self.allies

    def allies_of(self, p):
        return [q for q in self.players if q != p and self.allied(p, q)]

    def opponents(self, p):
        return [q for q in self.alive if q != p]

    def income(self, p):
        own = set(self.territories(p))
        return max(3, len(own) // 3) + sum(b for terrs, b in CONTINENTS.values() if own.issuperset(terrs))

    def connected(self, p, a, b):
        if self.owner[a] != p or self.owner[b] != p:
            return False
        seen, todo = {a}, [a]
        while todo:
            t = todo.pop()
            if t == b:
                return True
            for n in ADJ[t]:
                if n not in seen and self.owner[n] == p:
                    seen.add(n)
                    todo.append(n)
        return False

    def stalling(self):
        return self.round - 1 - self.progress >= STALL

    def note(self, tag, text):
        self.notes.append(f"{tag:<7} {text}")

    def _event(self, kind, actor, target=None, **data):
        self.events.append(Event(self.round, kind, actor, target, data))

    def setup(self):
        deal, seats = list(TERRITORIES), self.players[:]
        self.rng.shuffle(deal)
        self.rng.shuffle(seats)
        for i, t in enumerate(deal):
            self.owner[t], self.troops[t] = seats[i % len(seats)], 1
        for p in self.players:
            own = self.territories(p)
            for _ in range(START_TROOPS - len(own)):
                self.troops[self.rng.choice(own)] += 1
        self.order = self.players[:]
        self.rng.shuffle(self.order)
        for p in self.order:
            cap = self.bots[p].choose_capital(self)
            if self.owner.get(cap) != p:
                raise ValueError(f"{p}: capital {cap} is not its own territory")
            self.capital_of[p] = cap

    def request_alliance(self, p, q):
        if q == p or q not in self.alive or self.allied(p, q):
            raise ValueError(f"{p}: invalid ally request to {q}")
        self._event("request", p, q, accepted=None)
        self.events[-1].data["accepted"] = accepted = bool(self.bots[q].respond(self, p))
        if accepted:
            self.allies.add(frozenset((p, q)))
        self.note(p, f"ally request -> {q}: {'accepted' if accepted else 'declined'}")

    def break_alliance(self, p, q):
        pair = frozenset((p, q))
        if pair not in self.allies or pair in self.breaking:
            raise ValueError(f"{p}: no alliance with {q} to break")
        self.breaking[pair] = p
        self._event("break", p, q)
        self.note(p, f"breaks alliance with {q} (ends after this turn)")

    def trade(self, p, chosen):
        chosen = tuple(sorted(chosen, key=CARD_TYPES.index))
        if chosen not in SETS or Counter(chosen) - Counter(self.cards[p]):
            raise ValueError(f"{p}: invalid trade {chosen} from {self.cards[p]}")
        for c in chosen:
            self.cards[p].remove(c)
        self.note(p, f"trades {''.join(chosen)} for +{SETS[chosen]}")
        return SETS[chosen]

    def reinforce(self, p, n, bonus=False):
        placement = (self.bots[p].place_bonus if bonus else self.bots[p].place)(self, n)
        if sum(placement.values()) != n or any(self.owner[t] != p or k < 0 for t, k in placement.items()):
            raise ValueError(f"{p}: invalid placement {placement} of {n}")
        for t, k in placement.items():
            self.troops[t] += k
        self.note(p, f"places +{n}: " + " ".join(f"{t}+{k}" for t, k in sorted(placement.items()) if k))

    def attack(self, p, src, dst, commit):
        q = self.owner[dst]
        if self.owner[src] != p or dst not in ADJ[src] or q == p or not 1 <= commit < self.troops[src]:
            raise ValueError(f"{p}: invalid attack {src}->{dst} with {commit}")
        pair = frozenset((p, q))
        violation = pair in self.allies
        if violation:
            self.allies.discard(pair)
            self.breaking.pop(pair, None)
            self._violations += 1
        capital, defenders = dst in self.capitals(), self.troops[dst]
        won, lost_a, lost_d = battle(self.rng, commit, defenders, capital)
        self.troops[src] -= commit
        if won:
            self.owner[dst], self.troops[dst] = p, commit - lost_a
        else:
            self.troops[dst] -= lost_d
        self._event("attack", p, q, commit=commit, defenders=defenders, capital=capital, violation=violation)
        result = f"WON, {commit - lost_a} move in" if won else f"repelled, {dst} keeps {self.troops[dst]}"
        self.note(p, f"attacks {src}->{dst} ({q}) {commit}v{defenders}{' [capital]' if capital else ''}: {result}"
                  + (f"  ** VIOLATES alliance with {q} **" if violation else ""))
        if won:
            if capital:
                held = len(self.capitals_held(p))
                self.note(p, f"captures capital {dst} from {q} (capitals {held}/4)")
                if held > self.record:
                    self.record, self.progress = held, self.round
            if not self.territories(q):
                self.eliminate(p, q)
            if len(self.capitals_held(p)) == len(self.capital_of):
                self.winner = p
        return won

    def eliminate(self, p, q):
        self.alive.remove(q)
        self.progress = self.round
        for pair in [x for x in self.allies if q in x]:
            self.allies.discard(pair)
            self.breaking.pop(pair, None)
        got, self.cards[q] = self.cards[q], []
        self.cards[p] += got
        self.note(p, f"eliminates {q} and takes {len(got)} card(s)")
        while len(self.cards[p]) > HAND_LIMIT:
            chosen = self.bots[p].trade(self, True) or best_set(self.cards[p])
            self.reinforce(p, self.trade(p, chosen), bonus=True)

    def fortify(self, p, src, dst, k):
        if src == dst or not 1 <= k < self.troops[src] or not self.connected(p, src, dst):
            raise ValueError(f"{p}: invalid fortify {src}->{dst} x{k}")
        self.troops[src] -= k
        self.troops[dst] += k
        self.note(p, f"fortifies {src}->{dst} x{k}")

    def unrest(self):
        stalled = self.round - 1 - self.progress
        for _ in range(min(UNREST_MAX, 1 + (stalled - STALL) // 3) if stalled >= STALL else 0):
            stacks = [t for t in TERRITORIES if self.troops[t] > 1]
            if not stacks:
                return
            t = self.rng.choices(stacks, weights=[self.troops[s] for s in stacks])[0]
            before = self.troops[t]
            self.troops[t] -= min(before - 1, max(1, round(before * self.rng.uniform(0.3, 0.7))))
            self.pending.append(f"{'unrest':<7} no progress for {stalled} rounds: {t} ({self.owner[t]}) "
                                f"{before} -> {self.troops[t]}")

    def play_turn(self, p):
        bot, self.notes, self.pending, self._violations = self.bots[p], self.pending, [], 0
        stalling = self.stalling()
        bot.begin_turn(self)
        for q in bot.breaks(self):
            self.break_alliance(p, q)
        for q in bot.requests(self):
            self.request_alliance(p, q)
        forced = len(self.cards[p]) >= HAND_LIMIT
        chosen = bot.trade(self, forced) or (best_set(self.cards[p]) if forced else None)
        self.reinforce(p, self.income(p) + (self.trade(p, chosen) if chosen else 0))
        attacks = captured = 0
        while attacks < MAX_ATTACKS and not self.winner:
            move = bot.next_attack(self)
            if not move:
                break
            attacks += 1
            captured += self.attack(p, *move)
        if self.winner:
            return
        if captured and len(self.cards[p]) < HAND_LIMIT:
            card = self.rng.choice(CARD_TYPES)
            self.cards[p].append(card)
            self.note(p, f"draws a card ({card})")
        move = bot.fortify(self)
        if move:
            self.fortify(p, *move)
        for pair, breaker in list(self.breaking.items()):
            if breaker == p:
                self.allies.discard(pair)
                del self.breaking[pair]
        self._event("turn_end", p, attacks=attacks, allies=self.allies_of(p), violated=self._violations > 0,
                    stalling=stalling)

    def status(self, p):
        if p not in self.alive:
            return f"{p}  eliminated"
        cards = "".join(sorted(self.cards[p], key=CARD_TYPES.index)) or "-"
        caps = self.capitals_held(p)
        return (f"{p}  cards {cards:<5} | capitals {len(caps)}/4 {','.join(caps) or '-':<11} | "
                f"allies {','.join(self.allies_of(p)) or '-'}")

    def show(self, title):
        print(title)
        print(render(lambda t: f"{self.owner[t]}{'C' if t in self.capitals() else ''}{self.troops[t]}"))
        for p in self.players:
            print(self.status(p))
        for line in self.notes:
            print("  " + line)
        print("")

    def play(self):
        self.setup()
        print(render(lambda t: t))
        print("Bonuses: " + ", ".join(f"{n} +{b}" for n, (_, b) in CONTINENTS.items())
                 + ".  Cell = owner, C if capital, troops.  Cards: S soldier, H horse, C cannon.")
        print("Players: " + ", ".join(f"{p} {self.bots[p].label}" for p in self.players) + "\n")
        self.notes = [f"{'setup':<7} capital picks in turn order: "
                      + ", ".join(f"{p} {self.capital_of[p]}" for p in self.order)]
        self.show("=== Start ===")
        while not self.winner and (self.max_rounds is None or self.round < self.max_rounds):
            self.round += 1
            self.unrest()
            for p in self.order:
                if p in self.alive and not self.winner:
                    self.play_turn(p)
                    self.show(f"--- Round {self.round} | {p} {self.bots[p].label} ---")
        if self.winner:
            print(f"*** {self.winner} ({self.bots[self.winner].label}) holds all four capitals: wins in round "
                     f"{self.round} ***")
        else:
            print(f"No winner after {self.max_rounds} rounds. Capitals: "
                     + ", ".join(f"{p} {len(self.capitals_held(p))}" for p in self.players))
        return self.winner
