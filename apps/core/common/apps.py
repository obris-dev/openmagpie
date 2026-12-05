from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "common"

    def ready(self) -> None:
        # In ready() rather than a system check: it runs in every process
        # (the web server, management commands, the job tickers), so a
        # misconfigured install fails at deploy time, not at a user's login.
        from .session_scope import check_session_cookie_scope

        check_session_cookie_scope()
