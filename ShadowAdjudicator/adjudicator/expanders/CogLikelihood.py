# Expanders for the Cognitive Likelihood framework

from formula.Perception    import Perception
from formula.Not           import Not
from formula.LBelief       import LBelief
from formula.Knowledge     import Knowledge
from formula.Says          import Says
from formula.Predicate     import Predicate
from formula.Implication   import Implication
from formula.Justification import Justification
from utils                 import add_to_base, increment_time

# Threshold for belief at level 2
GAMMA = 2



# base is a list of Formula
# Implements the inference schemata [I^\ell_1] and [I^\ell_2]
# Returns True if base was modified (i.e. at least one schema was applied to at least one formula)
def intro_1_2(base):

  modifiedBase = False

  speech = list(filter(lambda x : isinstance(x, Says), base))

  # Keys are listeners, values are lists of formulae they heard
  # Will be used later to generate level-2 beliefs
  heard = {}

  for said in speech:
    l = said.listener
    f = said.formula

    # Add key-val pair for listener and formula, if not already in dict
    if   not l in heard: heard[l] = [f] 
    elif not f in heard[l]: heard[l].append(f)

    jus      = Justification(isgiven=False, formula=[said], schema="[I^\ell_1]")
    belief   = LBelief.from_args(said.listener, increment_time(said.time), said.formula, 1, jus) # Generate an LBelief in the heard formula at level-1
    if(add_to_base(base, belief)): modifiedBase = True               # Then add it if it is not already in the base

  for l,subformulae in heard.items():
    for s in subformulae:
      justifiers = []
      speakers = []
      maxtime = 't0'
      for f in filter(lambda x : x.listener == l and x.formula == s, speech):
          if not f.agent in speakers:
            speakers.append(f.agent)
            justifiers.append(f)
          if f.time > maxtime:
            maxtime = f.time

      if len(speakers) >= GAMMA:
        jus      = Justification(isgiven=False, formula=justifiers, schema="[I^\ell_2]")
        belief   = LBelief.from_args(said.listener, increment_time(said.time), said.formula, 2, jus)
        if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



# base is a list of Formula
# Implements the inference schemata [I^\ell_3] and [I^\ell_4]
# Returns True if base was modified (i.e. at least one schema was applied to at least one formula)
def intro_3_4(base):

  modifiedBase = False

  perceptions = list(filter(lambda x : isinstance(x, Perception), base))

  # Filtering for formulae of the form (not (Perceives! a t phi))
  not_perceptions = filter(lambda x : isinstance(x, Not) and isinstance(x.args[0], Perception), base)

  # [I^\ell_4]
  # Expand all perceptions into evident beliefs
  for f in perceptions:
    jus      = Justification(isgiven=False, formula=[f], schema="[I^\ell_4]")
    belief   = LBelief.from_args(f.agent, f.time, f.formula, 4, jus) # Generate an LBelief in the perceived formula at level-4 "evident"
    if(add_to_base(base, belief)): modifiedBase = True               # Then add it if it is not already in the base

  # [I^\ell_3]
  # Expand all not percepts into not evident beliefs
  for g in not_perceptions:
    subg     = g.args[0] # The perception within the negation
    jus      = Justification(isgiven=False, formula=[g], schema="[I^\ell_3]")
    belief   = Not.from_args(LBelief.from_args(subg.agent, subg.time, subg.formula, 4, jus))
    if(add_to_base(base, belief)): modifiedBase = True

  # Also, if the agent perceived phi in the past, add a overwhelmingly likely belief
    for f in perceptions:
      if f.formula == subg.formula and f.agent == subg.agent and f.time < subg.time:
        jus      = Justification(isgiven=False, formula=[f,g], schema="[I^\ell_3]")
        belief   = LBelief.from_args(f.agent, subg.time, f.formula, 3, jus)
        if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



# base is a list of Formula
# Implements the inference schema [I^\ell_5]
# Returns True if base was modified (i.e. the schema was applied to at least one formula)
def intro_5(base):

  modifiedBase = False

  speech    = list(filter(lambda x : isinstance(x, Says), base))
  knowledge = list(filter(lambda x: isinstance(x, Knowledge) and isinstance(x.formula, Predicate) and x.formula.name == "Authoritative", base))

  for k in knowledge:
    s = str(k.formula.args[0])
    a = k.agent
    t = k.time

    for said in speech:
      if said.agent == s and said.listener == a and said.time == t:
        jus      = Justification(isgiven=False, formula=[said,k], schema="[I^\ell_5]")
        belief   = LBelief.from_args(a, increment_time(t), said.formula, 5, jus)
        if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



def drop(base):

  modifiedBase = False

  beliefs = list(filter(lambda x : isinstance(x, LBelief), base))

  for b1 in beliefs:
    a1 = b1.agent
    t1 = b1.time
    l1 = b1.likelihood
    f1 = b1.formula

    f = Not.from_args(f1)

    for b2 in beliefs:
      a2 = b2.agent
      t2 = b2.time
      l2 = b2.likelihood
      f2 = b2.formula

      if a1 == a2 and t1 < t2 and l1 < l2 and f == f2:
        jus      = Justification(isgiven=False, formula=[b1,b2], schema="[I^\ell_{DROP}]")
        belief   = Not.from_args(LBelief.from_args(a2, t2, f1, l1), jus)
        if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



def sym_neg(base):

  modifiedBase = False

  beliefs = list(filter(lambda x : isinstance(x, LBelief), base))

  for b in beliefs:
    if not b.probability == '': continue

    l = -1 * b.likelihood

    if isinstance(b.formula, Not): # Apply [I^\ell_{\neg2}]
      f = b.formula.args[0]
    else:                          # Apply [I^\ell_{\neg1}]
      f = Not.from_args(b.formula)

    jus      = Justification(isgiven=False, formula=[b], schema="[I^\ell_{\\neg}]")
    belief   = LBelief.from_args(b.agent, b.time, f, l, jus)
    if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



def modus_ponens(base):

  modifiedBase = False

  imps = list(filter(lambda x : isinstance(x, Implication), base))

  for f in imps:
    p = f.args[0]
    q = f.args[1]

    try:
      idx = base.index(p)
      jus = Justification(isgiven=False, formula=[f,base[idx]], schema="Modus Ponens")
      q.justification = jus
      if(add_to_base(base, q)): modifiedBase = True

    except ValueError:
      continue


  return modifiedBase

