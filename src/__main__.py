"""Allow ``python -m src ...`` to behave like the ``pulse-monitor`` script."""

from .cli import run

if __name__ == "__main__":
    run()
