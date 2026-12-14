# Global Settings for ShadowAdjudicator

# Import termcolor, offering the option to install via pip if not available
try:
  from termcolor import colored
  ENABLE_COLOR_OUTPUT = True
except ModuleNotFoundError:
  print("termcolor package must be installed for color output.")
  while True:
    res = input("Install termcolor? [y/n]\n")
    if res == 'y':
      import subprocess, sys
      subprocess.check_call([sys.executable, "-m", "pip", "install", "termcolor"])
      from termcolor import colored
      ENABLE_COLOR_OUTPUT = True
      break
    elif res == 'n':
      print("Defaulting to non-color output...")
      ENABLE_COLOR_OUTPUT = False
      break



SPINDENT = "-->"           # Indent to indicate ShadowProver portion of proof
