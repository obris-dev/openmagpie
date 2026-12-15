"""The chain service's refusals (split from `_actions.py`, which re-exports
them, to keep it under the length cap)."""

from openmagpie_schema.watch import PATH_MAX_ACTIONS
from watches.policy import PolicyError


class ConcurrentChainError(RuntimeError):
    """Another chain mutation holds `path_chain_lock` for this path. The
    caller maps this to a 409 ; the operator retries. Its message is shown as
    is (a 409's detail is user copy), so it names no internals."""

    def __init__(self) -> None:
        super().__init__("someone else is changing this watch's steps; try again in a moment")


class ChainFullError(PolicyError):
    """The chain already holds PATH_MAX_ACTIONS steps. A PolicyError, so every
    caller that maps one to a 400 refuses this too."""

    def __init__(self) -> None:
        super().__init__(f"a watch has at most {PATH_MAX_ACTIONS} steps")
