"""Deploys the registry contract to the configured chain."""
import sys

from .chain import ChainError, deploy

if __name__ == "__main__":
    try:
        print(f"CodeProofRegistry deployed at {deploy()}")
    except ChainError as error:
        sys.exit(str(error))
