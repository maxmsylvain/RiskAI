# Constructors for the Cognitive Likelihood framework

from formula.Modal         import Modal
from formula.LBelief       import LBelief
from formula.Not           import Not
from formula.Justification import Justification
from utils                 import add_to_base, inconsistent, increment_time



# Inferring a belief at level 0 requires nothing; hence if our goal is a level 0 belief, we can infer it immediately
def intro_0(base, goal, expanders, constructors):
  if isinstance(goal, LBelief) and goal.likelihood == 0:
    if add_to_base(base, goal):
      goal.justification = Justification(isgiven=False, formula=[], schema="[I^\ell_0]")
      return True
  return False



# base -- List(Formula)
# goal -- Formula
#
# Attempts to apply inference schema I^\ell_{WLP} to prove goal
# That is, if the sub-formula of goal is provable from the sub-formulae of some
# annotated beliefs, we can induce a belief in the sub-goal at the weakest likelihood
# of any of the beliefs whose sub-formulae were used in the argument.
#
# Returns True if base was modified (i.e. schema was applied to at least one formula)
#
def weakest_link_principle(base, goal, expanders, constructors):
  from argument_constructor import construct_argument # Needs to be in function to avoid circular import

  # This schema is only applicable if the goal is a LBelief
  if not isinstance(goal, LBelief): return False

  modifiedBase = False

  a = goal.agent
  t = goal.time
  l = goal.likelihood

  # We filter here for beliefs that are no weaker than the goal (since if weaker beliefs are
  # used, we can't derive a belief in the goal at the level we desire)
  beliefs = list(filter(lambda x : isinstance(x, LBelief) and x.agent == a and x.time == t and x.likelihood >= l, base))

  sub_base = list(map(lambda x : x.formula, beliefs))
  sub_goal = goal.formula

  found = construct_argument(sub_base, sub_goal, expanders, constructors)

  if not found is None:
    jus    = Justification(isgiven=False, formula=beliefs, schema="[I^\ell_{WLP}]")
    belief = LBelief.from_args(a, t, found, l, jus)
    if add_to_base(base, belief):
      modifiedBase = True

  return modifiedBase



# Belief propagation is really an expander, but it is cleaner to implement as a
# constructor as it requires access to the goal which expanders don't generally get
def prop(base, goal, expanders, constructors):
  from argument_constructor import construct_argument # Needs to be in function to avoid circular import

  # This schema is only applicable if the goal is a LBelief
  if not isinstance(goal, LBelief): return False

  modifiedBase = False

  modals  = list(filter(lambda x : isinstance(x, Modal), base)) + [goal]
  beliefs = list(filter(lambda x : isinstance(x, LBelief) and x.likelihood >= 0, base))

  notbeliefs = list(filter(lambda x : isinstance(x, Not) and isinstance(x.args[0], LBelief), base))

  # Compute the highest time point in the assumption base or goal
  # (There's no point propagating beliefs past this time)
  maxtime = goal.time
  for f in modals:
    subf = f
    while True:
      if subf.time > maxtime:
        maxtime = subf.time
      subf = subf.formula
      if not isinstance(subf, Modal): break

  for b in beliefs:
    t1 = b.time
    t2 = increment_time(t1)

    if t2 > maxtime: continue

    nb = Not.from_args(LBelief.from_args(b.agent, t2, b.formula, b.likelihood, probability=b.probability))

    # If we haven't proven the negation of the belief at the next time step,
    # we can propagate it to the next timestep
    if not nb in notbeliefs:
      jus      = Justification(isgiven=False, formula=[b], schema="[I^\ell_{PROP}]")
      belief   = LBelief.from_args(b.agent, t2, b.formula, b.likelihood, jus, b.probability)
      if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase

