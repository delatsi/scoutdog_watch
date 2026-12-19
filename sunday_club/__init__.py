"""The Sunday Club: deterministic golf-concierge business rules.

Everything here is plain stdlib Python. The OpenClaw agent calls the CLI in
``sunday_club.cli`` and narrates the JSON it returns; seat allocation, money
arithmetic and approval checks never go through a model.
"""

__version__ = "0.1.0"
