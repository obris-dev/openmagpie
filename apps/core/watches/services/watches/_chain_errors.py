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


class StepMovedError(RuntimeError):
    """A move that names where its step was (`from_rank`) when the step is no
    longer there: the list it was asked from is out of date. The caller maps
    this to a 409 (as a concurrent change); its message is shown as is."""

    def __init__(self) -> None:
        super().__init__("this watch's steps changed since they were read; read them again and retry")


class ChainFullError(PolicyError):
    """The chain already holds PATH_MAX_ACTIONS steps. A PolicyError, so every
    caller that maps one to a 400 refuses this too."""

    def __init__(self) -> None:
        super().__init__(f"a watch has at most {PATH_MAX_ACTIONS} steps")


class MoveRankError(ValueError):
    """A move to a rank past the chain's last step, refused (a 400 under the
    body's `rank`), where an add puts a step past the end last: a move names
    a place among the steps there are, so a rank past them is a mistake, not
    "the end". Not a PolicyError: it's about the request's `rank`, not a step's
    settings."""

    def __init__(self, last: int) -> None:
        super().__init__(f"this watch's steps go up to rank {last}")
