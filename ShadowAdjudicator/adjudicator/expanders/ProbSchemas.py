# Expanders for the Probability Laws used in Chapter 7 of Giancola's Dissertation

from formula.LBelief       import LBelief
from formula.Odds          import Odds
from formula.Or            import Or
from formula.Not           import Not
from formula.Justification import Justification
from utils                 import add_to_base, increment_time

from fractions import Fraction



def prob_intro(base):

  modifiedBase = False

  odds = list(filter(lambda x : isinstance(x, LBelief) and isinstance(x.formula, Odds), base))

  for f in odds:
    i = len(f.formula.positive)
    j = len(f.formula.negative)
    prob = Fraction(i, i+j)

    jus    = Justification(isgiven=False, formula=f, schema="Probabilistic Belief Intro")
    belief = LBelief.from_args(f.agent, f.time, f.formula.formula, f.likelihood, jus, prob)
    if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



# base is a list of Formula
# Implements the inference schema for the Additive Law of Probability
# Returns True if base was modified (i.e. at least one schema was applied to at least one formula)
def prob_law_add(base):

  modifiedBase = False

  # Beliefs with likelihood and probability
  lp_beliefs = list(filter(lambda x : isinstance(x, LBelief) and not x.likelihood == '' and not x.probability == '', base))

  for i in range(len(lp_beliefs)):
    for j in range(i+1, len(lp_beliefs)):
      b1   = lp_beliefs[i]
      b2   = lp_beliefs[j]

      if b1.agent == b2.agent and b1.time == b2.time and not (isinstance(b1.formula, Or) and isinstance(b2.formula, Or)):
        l = min(b1.likelihood, b2.likelihood)
        p = b1.probability + b2.probability

        sub1 = b1.formula
        sub2 = b2.formula

        jus    = Justification(isgiven=False, formula=[b1, b2], schema="Additive Law of Probability")
        belief = LBelief.from_args(b1.agent, b1.time, Or.from_args([sub1, sub2]), l, jus, p)
        if(add_to_base(base, belief)): modifiedBase = True


  return modifiedBase



# base is a list of Formula
# Implements the inference schema for the Subtractive Law of Probability
# Returns True if base was modified (i.e. at least one schema was applied to at least one formula)
def prob_law_sub(base):

  modifiedBase = False

  disjuncts = list(filter(lambda x : isinstance(x, LBelief) and not x.likelihood == '' and not x.probability == '' and isinstance(x.formula, Or) and len(x.formula.args) == 2, base))
  beliefs   = list(filter(lambda x : isinstance(x, LBelief) and not x.likelihood == '' and not x.probability == '', base))

  for d in disjuncts:

    d0 = d.formula.args[0]
    d1 = d.formula.args[1]

    for b in beliefs:
      subf = b.formula

      if (not d.agent == b.agent) or (not d.time == b.time): continue

      l      = min(d.likelihood, b.likelihood)
      p      = d.probability - b.probability
      jus    = Justification(isgiven=False, formula=[d, b], schema="Subtractive Law of Probability")

      if subf == d0:
        belief = LBelief.from_args(b.agent, b.time, d1, l, jus, p)
        if(add_to_base(base, belief)): modifiedBase = True

      elif subf == d1:
        belief = LBelief.from_args(b.agent, b.time, d0, l, jus, p)
        if(add_to_base(base, belief)): modifiedBase = True


  return modifiedBase



def prob_law_dis_syl(base):

  modifiedBase = False

  disjuncts = list(filter(lambda x : isinstance(x, LBelief) and not x.likelihood == '' and not x.probability == '' and isinstance(x.formula, Or), base))
  beliefs   = list(filter(lambda x : isinstance(x, LBelief) and not x.likelihood == '' and x.probability == '', base))

  for d in disjuncts:

    d_list  = []
    nd_list = []
    for dj in d.formula.args:
      d_list.append(dj)
      nd_list.append(Not.from_args(dj))

    for b in beliefs:
      subf = b.formula

      if (not d.agent == b.agent) or (not d.time == b.time): continue

      try:
        idx    = nd_list.index(subf)
        d_list = d_list[:idx] + d_list[idx+1:]

        if len(d_list) == 1:
          f = d_list[0]
        else:
          f = Or.from_args(d_list)

        l      = min(d.likelihood, b.likelihood)
        p      = d.probability
        jus    = Justification(isgiven=False, formula=[d, b], schema="Probabilistic Disjunctive Syllogism")
        belief = LBelief.from_args(b.agent, b.time, f, l, jus, p)

        if(add_to_base(base, belief)): modifiedBase = True

      except ValueError:
        continue


  return modifiedBase

