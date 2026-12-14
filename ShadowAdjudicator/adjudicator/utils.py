from SETTINGS import *

from time     import time

# ShadowProver interface
import sys
sys.path.insert(1, '/pylibs/interface')
import interface



# base    -- List(Formula)
# formula -- Formula
# Add a formula to the base
# Checks if formula is already there first
def add_to_base(base, formula):
  if(not formula in base):
    base.append(formula)
    return True
  return False



# Returns a list of String representations of the formulae in base
# if remove_lb is True, LBeliefs are removed from the base
# else their annotations are removed
#
# Also performs other preparations for passing base to ShadowProver
# e.g. ShadowProver currently only supports a Says operator with a speaker (no listener)
def prep_base_for_sp(base, remove_lb):
  from formula.LBelief import LBelief
  from formula.Says    import Says

  out = []

  for f in base:
    if isinstance(f, LBelief):
      if not remove_lb and f.likelihood >= 0:
        out.append(f.fstring_no_ann)
    elif isinstance(f, Says):
      out.append(f.fstring_no_listener)
    else:
      out.append(f.fstring)

  return out


# Returns true if the assumption base contains inconsistent beliefs
# by casting Beliefs & LBeliefs down their sub-formulae & attempting
# to prove zeta, a reserved symbol (hence, only provable if the base
# is inconsistent)
def inconsistent(base):
  from formula.LBelief import LBelief
  from formula.Belief  import Belief

  new_base = []
  for f in base:
    # Need two separate cases -- otherwise second case would always trigger (LBeliefs are Beliefs)
    if isinstance(f, LBelief):
      if f.likelihood > 0:
        new_base.append(str(f.formula))
    elif isinstance(f, Belief):
      new_base.append(str(f.formula))

  color_print("Calling ShadowProver (inconsistency check)...", 'blue')
  consistency_check = interface.prove(new_base, "zeta")
  color_print("ShadowProver Done.", 'blue')

  if(consistency_check == "FAILED"): return False
  else:                              return True



# assumptions -- List(String)
# goal        -- String
#
# Runs ShadowProver on the input and prints a String containing the output as well as timing
# Returns True if ShadowProver found a proof
#
def sp_time_test(assumptions, goal):
  start = time()
  out   = interface.prove(assumptions, goal)
  stop  = time()
  elapsed = stop - start

  if(out != "FAILED"):
    print("Proof found in " + str(elapsed) + " seconds.")
    print("PROOF OF: " + goal)
    print(out)
    return True

  print("Failed to find a proof in " + str(elapsed) + " seconds.")
  return False



# t -- String
#
# t must be a time index e.g. "t3"
# Returns a String with the next time increment e.g. "t4"
def increment_time(t):
  return 't' + str(int(t[1]) + 1)




def color_print(output, color=None, on_color=None, attrs=None):
  print(color_str(output, color, on_color, attrs), flush=True)



def color_str(output, color=None, on_color=None, attrs=None):
  if ENABLE_COLOR_OUTPUT: output = colored(output, color, on_color, attrs=attrs)
  return output

