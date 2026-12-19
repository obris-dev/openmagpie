"""Reading a secret (a token, an API key) without it ever touching argv."""

from __future__ import annotations

import getpass
import os
import sys

import typer

from ... import console


def _read_secret(prompt: str, *, hint: str | None = None) -> str:
    """The first line of piped stdin, else a hidden prompt (after `hint`,
    when given). Ctrl-C or Ctrl-D at the prompt exits 130, not a traceback."""
    if not sys.stdin.isatty():
        return sys.stdin.readline().strip()
    if hint:
        console.log(hint)
    try:
        return getpass.getpass(f"{prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        console.warn("\nCancelled.")
        raise typer.Exit(code=130) from None


def _ask(prompt: str, *, default: str | None = None) -> str:
    """A plain prompt (Enter takes `default` when given). Ctrl-C or Ctrl-D
    exits 130, as a hidden prompt does, never typer's "Aborted!" and 1."""
    try:
        return str(typer.prompt(prompt, default=default)).strip()
    except typer.Abort:
        console.warn("\nCancelled.")
        raise typer.Exit(code=130) from None


def _read_secret_from(env_var: str | None, prompt: str) -> str:
    """A secret from the first line of piped stdin (given for this one
    command, so it beats the env var), else `$env_var` when set (said, so a
    stale one is never used unseen), else a hidden prompt; never argv. Exits
    1 when none came."""
    if not sys.stdin.isatty():
        piped = sys.stdin.readline().strip()
        if piped:
            return piped
    from_env = os.environ.get(env_var, "").strip() if env_var else ""
    if from_env:
        console.hint(f"Using the {prompt} from ${env_var}.")
        return from_env
    if sys.stdin.isatty():
        secret = _read_secret(prompt)
        if not secret:
            console.error(f"No {prompt} entered.")
            raise typer.Exit(code=1)
        return secret
    where = f"Set {env_var}, pipe" if env_var else "Pipe"
    console.error(f"No {prompt}. {where} it on stdin, or run interactively.")
    raise typer.Exit(code=1)


def _refuse_piped_unconfirmed(noun: str, *, yes: bool, dry_run: bool) -> None:
    """Piped input has no prompt to confirm: refused up front, before a
    secret is read or a service is asked (a check, a signal's columns), in
    `webhook`'s words. For a command whose stdin may carry the secret."""
    if not yes and not dry_run and not sys.stdin.isatty():
        console.warn(
            f"Piped input: can't prompt for confirmation. Re-run with --yes to {noun}, or --dry-run to check only."
        )
        raise typer.Exit(code=1)
