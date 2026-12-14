# RiskAI: Risk Capital Conquest with four autonomous bots

One logical reasoning bot (R) plays against three personality bots on a 16-territory map.  The board is printed after every turn until one player holds all four capitals.

Needs Python 3 and Java 17+. Install py4j with `pip install -r requirements.txt`.

```
python risk.py                 # random seed
python risk.py --seed 1        # replay a game; --max-rounds N stops it early (default: play to a winner)
python risk.py batch N         # play N games, print each winner, then each bot's win percentage
```

The ShadowProver/Spectra gateway (one JVM) starts automatically. A game takes a few seconds.

With a high enough batch size, the games should converge to Red bot winning (my bot)
