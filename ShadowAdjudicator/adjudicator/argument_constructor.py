# Functions for generating arguments
# (Both finding arguments and constructing String forms of them)

from formula.Formula                  import Formula
from formula.LBelief                  import LBelief
from formula.Justification            import Justification
from expanders.CogLikelihood          import intro_1_2, intro_3_4, intro_5, drop, sym_neg, modus_ponens
from constructors.CogLikelihood       import intro_0, weakest_link_principle, prop
from expanders.ProbSchemas            import prob_intro, prob_law_add, prob_law_sub, prob_law_dis_syl
from utils                            import add_to_base, inconsistent, color_print, color_str, prep_base_for_sp

# ShadowProver interface
import sys
sys.path.insert(1, '/pylibs/interface')
import interface

INDENT   = "  "  # Amount of indent for sub-parts of arguments
SPINDENT = "-->" # Indent to indicate ShadowProver portion of argument

DEFAULT_EXPANDERS    = [modus_ponens, intro_1_2, intro_3_4, intro_5, drop, sym_neg, prob_intro, prob_law_add, prob_law_sub, prob_law_dis_syl]
DEFAULT_CONSTRUCTORS = [intro_0, prop, weakest_link_principle]

# base         -- List(Formula)
# goal         -- Formula
# expanders    -- List(Function Handle)
# constructors -- List(Function Handle) || None
#
# This is the main function that should be used to call ShadowAdjudicator
# Its functionality parallels the prove function in ShadowProver
# It attempts to construct an argument for goal using the formulae in base
#
# Returns a String argument on success, "FAILED" otherwise
def solve(base, goal, expanders=DEFAULT_EXPANDERS, constructors=DEFAULT_CONSTRUCTORS):
  found = construct_argument(base, goal, expanders, constructors)
  if(found == None):
    return color_str("FAILED", 'red', attrs=['bold'])
  else:
    return generate_argument_string(found, base)


# base         -- List(Formula)
# goal         -- Formula
# expanders    -- List(Function Handle)
# constructors -- List(Function Handle) || None
#
# Attempts to construct an argument for the goal given the list of assumptions in base.
#
# The functions in expanders attempt to apply annotated modal inference schemata to the formulae in base.
# They are such that they don't need to know the goal. They can simply "expand" the base if they find formulae
# upon which an inference schema can be applied. (See adjudicator/expanders for these functions).
#
# The functions in constructors attempt to apply either an annotated modal inference scehma or the definition
# of a Strength Factors level to the goal. The specific definitions depends on the specification of Strength
# Factors that are used. Several have been specified in various papers, and a subset of those have been implemented.
# (See adjudicator/constructors).
#
# The set of expanders and constructors are passed to the constructors in case they need to recursively call this
# function (e.g. to construct a sub-argument)
#
def construct_argument(base, goal, expanders, constructors):

  progress = True

  while(progress):

    progress = False

    # Try all expanders
    for expand in expanders:
      if(expand(base)): progress = True

    # An argument for the goal has been constructed -- return argument
    if(goal in base):
      goal_found = base[base.index(goal)] # Find goal_formula in base (which will contain the justification)
      return goal_found

    # Try all constructors
    for constructor in constructors:
      if(constructor(base, goal, expanders, constructors)): progress = True

    # An argument for the goal has been constructed -- return argument
    if(goal in base):
      goal_found = base[base.index(goal)] # Find goal_formula in base (which will contain the justification)
      return goal_found

    # Shadow away likelihoods and call ShadowProver
    # (if goal doesn't have likelihood, otherwise it won't be possible for SP to find an argument)
    if not progress and not isinstance(goal, LBelief):
      out = prove_via_shadowprover(base, goal)

      if(not out == "FAILED"):
        sp_justifiers = []
        sp_out_sanitized = " ".join(out.split()) # Squish any extra spaces
        for f in base:
          if str(f) in sp_out_sanitized and not f == goal:
            sp_justifiers.append(f)

        goal.justification = Justification(isgiven=False, formula=sp_justifiers, sp_output=out)
        return goal


  # If all constructors & expanders
  # failed to return any new formulae, we're done
  return None



# base       -- List(Formula)
# goal       -- Formula       (but NOT annotated -- must be acceptable by ShadowProver) 
# 
# Function calls ShadowProver, attempting to prove the goal
# It first tries casting any annotated beliefs down to standard beliefs
# If this generates an inconsistency, it removes annotated beliefs entirely
# and calls ShadowProver again.
# It returns ShadowProver's output, either a proof or "FAILED"
# 
# TODO
# Note that there are cases where the full annotated belief set, with annotations removed,
# is inconsistent, but that a proof could be found with some subset of the annotated belief set.
# Currently such a proof wouldn't be found; achieving this would require more sophisticated
# proof techniques.
#
def prove_via_shadowprover(base, goal):

  sp_goal = str(goal)

  # Only need to check for inconsistency if there are LBeliefs in the base
  need_consist_check = any(isinstance(f, LBelief) for f in base)

  # If the assumption base contains inconsistent beliefs...
  if(need_consist_check and inconsistent(base)): remove_lb = True
  else:                                          remove_lb = False

  sp_base = prep_base_for_sp(base, remove_lb)

  color_print("Calling ShadowProver (goal=" + sp_goal + ")...", 'blue')
  out = interface.prove(sp_base, sp_goal)
  color_print("ShadowProver Done.", 'blue')

  return out



# formula -- Formula
# base    -- List(Formula)
#
# Returns a string containing an argument justifying "formula"
# The helper function recursively traces justifications of supporting
# formulae in "base"
#
def generate_argument_string(formula, base):
  return generate_argument_string_helper(formula, base, "", [])



# sep           -- String        -- Spaces, e.g. "  ", to indent recursive argument steps further in
# already_added -- List(Formula) -- Any formula which have already been justified (or are being justified in calls to the helper up the stack)
#
def generate_argument_string_helper(formula, base, sep, already_added):

  if(formula in already_added): return ""

  # Ensures that any subsequent recursive calls to the helper function won't
  # attemmpt to justify the formula we're currently justifying (causing an infinite
  # loop)
  already_added.append(formula) 

  # Color top-level proof line bold green
  # and sub-proof lines green
  if sep == "": out = color_str("PROOF OF: " + str(formula) + "\n", 'green', attrs=['bold'])
  else:         out = sep + color_str("PROOF OF: " + str(formula), 'green') + '\n'

  out += formula.justification.string_with_indent(sep)

  # If formula is given, we're done
  if(formula.justification.isgiven): return out

  justifier = formula.justification.formula # Formula(e) which justify formula
  sep      += INDENT                        # Increase indent

  # If justified (in part or in whole) using ShadowProver, it won't be obvious which formulae in the
  # base ShadowProver needed to construct its proof
  # While not perfect, this is a "hacky" (but currently, the most easily implemented) way to trace
  # which assumptions ShadowProver used. That is, we see which formulae are contained in SP's output
  if not formula.justification.sp_output == None:
    sp_out_sanitized = " ".join(formula.justification.sp_output.split()) # Squish any extra spaces

    for f in base:                                                          # If a formula in the base (which is not
      if(str(f) in sp_out_sanitized and not f == formula):                  # the one currently being justified -- think
        out += generate_argument_string_helper(f, base, sep, already_added) # infinite loop) appears in the ShadowProver
        already_added.append(f)                                             # output, include it's justification

  # If no justifying formula(e), we're done
  # (Possible reasons -- used ShadowProver (and hence can't track which formuale were used)
  #                   -- used a schema which requires no formulae to invoke)
  elif justifier == None: return out

  elif(isinstance(justifier, Formula)):                                         # If justification is a single formula
    out += generate_argument_string_helper(justifier, base, sep, already_added) # Recursively output its justification

  else:                                                                # If it's a list of formulae
    for f in justifier:                                                # Recursively output justifications of each formula       
      out += generate_argument_string_helper(f, base, sep, already_added)
      already_added.append(justifier)

  return out

