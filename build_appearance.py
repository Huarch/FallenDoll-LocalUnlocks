"""Build only; never install, launch the game or compute game-file digests."""
from native_build_common import build_module

if __name__ == "__main__":
    build_module('appearance')
