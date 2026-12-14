from formula.SFBelief      import SFBelief
from formula.Perception    import Perception
from formula.Predicate     import Predicate
from formula.Says          import Says
from formula.Function      import Function
from formula.Modal         import Modal
from formula.Justification import Justification
from utils                 import add_to_base


def perception_to_evident_belief(base):

  modifiedBase = False

  perceptions = filter(lambda x : isinstance(x, Perception), base)

  for f in perceptions:
    jus      = Justification(isgiven=False, formula=[f], schema="Perception => Evident Belief")
    belief   = SFBelief.from_args(f.agent, f.time, f.formula, 5, jus)                           # Generate an SFBelief in the perceived formula at level-5 "evident"
    if(add_to_base(base, belief)): modifiedBase = True                                          # Then add it if it is not already in the base

  return modifiedBase



def cog_near_transitive(base):

  modifiedBase = False

  for formula1 in base:

    if(isinstance(formula1, SFBelief)):
      subformula1 = formula1.formula

      if(isinstance(subformula1, Predicate) and subformula1.name == "Near"):
        p1 = subformula1.args[0]
        p2 = subformula1.args[1]

        for formula2 in base:
    
          if(isinstance(formula2, SFBelief)):
            subformula2 = formula2.formula

            if(isinstance(subformula2, Predicate) and subformula2.name == "Near"):
              if(subformula2.args[0] == p2):
                if(formula1.agent == formula2.agent):
                  if(formula1.time == formula2.time):
                    p3 = subformula2.args[1]
                    strength = max(0, min(formula1.strength, formula2.strength)-1)
                    jus      = Justification(isgiven=False, formula=[formula1,formula2], schema="Cognitive Transitivity of Nearness")
                    belief   = SFBelief.from_args(formula1.agent, formula1.time, Predicate.from_args("Near", [p1, p3]), strength, jus)
                    if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



def naive_testimony(base):

  modifiedBase = False

  for formula in base:

    if(isinstance(formula, Says)):
      subformula = formula.formula

      jus      = Justification(isgiven=False, formula=formula, schema="Naive Testimony Inference")
      belief   = SFBelief.from_args("operator", formula.time, subformula, 3, jus)
      if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase



def cog_identity_indiscernables(base):

  modifiedBase = False

  for formula1 in base:
    agent = formula1.agent
    time  = formula1.time
  
    if(isinstance(formula1, SFBelief)):
      subformula1 = formula1.formula
      strength1   = formula1.strength

      # Find a Near predicate for x and y
      if(isinstance(subformula1, Predicate) and subformula1.name == "Near"):
        x = subformula1.args[0]
        y = subformula1.args[1]

        # Find Fx
        for formula2 in base:

          if(isinstance(formula2, SFBelief) and formula2.agent == agent and formula2.time == time):
            subformula2 = formula2.formula
            strength2   = formula2.strength

            # F can be a Predicate or a Modal, but must have x as its first argument
            if((isinstance(subformula2, Predicate) or isinstance(subformula2, Modal)) and subformula2.args[0] == x):
              if(isinstance(subformula2, Predicate)): f = subformula2.name
              else:                                   f = str(subformula2).split()[0][1:] # Extracts name of Modal from formula string e.g. "Believes!"

              if(not(f == "Near")):

                # Find Fy
                for formula3 in base:

                  if(isinstance(formula3, SFBelief) and formula3.agent == agent and formula3.time == time):
                    subformula3 = formula3.formula
                    strength3   = formula3.strength

                    if((isinstance(subformula3, Predicate) or isinstance(subformula3, Modal)) and subformula3.args[0] == y):
                      if(isinstance(subformula3, Predicate)): f1 = subformula3.name
                      else:                                   f1 = str(subformula3).split()[0][1:]
                      if(f == f1): # We found a Predicate/Modal that x and y share

                        # Find Gx
                        for formula4 in base:

                          if(isinstance(formula4, SFBelief) and formula4.agent == agent and formula4.time == time):
                            subformula4 = formula4.formula
                            strength4   = formula4.strength


                            if((isinstance(subformula4, Predicate) or isinstance(subformula4, Modal)) and subformula4.args[0] == x):
                              if(isinstance(subformula3, Predicate)): g = subformula4.name
                              else:                                   g = str(subformula4).split()[0][1:]
                              if(not(f == g) and not (g == "Near")): # F and G must be distinct


                                # Find Gy
                                for formula5 in base:

                                  if(isinstance(formula5, SFBelief) and formula5.agent == agent and formula5.time == time):
                                    subformula5 = formula5.formula
                                    strength5   = formula5.strength

                                    if((isinstance(subformula5, Predicate) or isinstance(subformula5, Modal)) and subformula5.args[0] == y):
                                      if(isinstance(subformula5, Predicate)): g1 = subformula5.name
                                      else:                                   g1 = str(subformula5).split()[0][1:]
                                      if(g == g1): # We found a second Predicate/Modal that x and y share

                                        jus      = Justification(isgiven=False, formula=[formula1,formula2,formula3,formula4,formula5], schema="Cognitive Identity of Indiscernables")
                                        strength = max(0, min(strength1, strength2, strength3, strength4, strength5) - 1)
                                        subf     = Function.from_args('=', [x,y])
                                        belief   = SFBelief.from_args(agent, time, subf, strength, jus)
                                        if(add_to_base(base, belief)): modifiedBase = True

  return modifiedBase

