import argparse
import contextlib
import io
import os
import random
import signal
import sys
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def stop(*_):
    os._exit(130)


def game(seed, max_rounds):
    from game.engine import Game
    from game.personas import Aggressive, Diplomat, Turtle
    from logic.main_bot import MainBot
    return Game({"R": MainBot("R"), "B": Aggressive("B"), "G": Turtle("G"), "Y": Diplomat("Y")},
                seed=seed, max_rounds=max_rounds)


def quiet(job):
    i, seed, max_rounds = job
    print(f"Starting game {i + 1}...", flush=True)
    with contextlib.redirect_stdout(io.StringIO()):
        return i, game(seed, max_rounds).play()


def main():
    signal.signal(signal.SIGINT, stop)
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", choices=["batch"], help="batch N: play N games and show only the winners")
    ap.add_argument("n", nargs="?", type=int, default=1)
    ap.add_argument("--seed", type=int, help="replay a game (default: random)")
    ap.add_argument("--max-rounds", type=int, help="stop after this many rounds (default: play until someone wins)")
    ap.add_argument("--workers", type=int, default=3, help="batch games played at once (default: 3)")
    args = ap.parse_args()
    seed = random.randrange(10 ** 6) if args.seed is None else args.seed

    if not args.mode:
        print(f"seed {seed}")
        game(seed, args.max_rounds).play()
        return
    wins = Counter()
    with ProcessPoolExecutor(args.workers, initializer=signal.signal, initargs=(signal.SIGINT, stop)) as pool:
        pending = {pool.submit(quiet, (i, seed + i, args.max_rounds)) for i in range(args.n)}
        while pending:
            done, pending = wait(pending, timeout=1, return_when=FIRST_COMPLETED)
            for f in done:
                i, w = f.result()
                wins[w] += 1
                print(f"Game {i + 1}: {w or 'no winner'}", flush=True)
    print("  ".join(f"{p} {100 * wins[p] / args.n:.1f}%" for p in ("R", "B", "G", "Y")))


if __name__ == "__main__":
    main()
