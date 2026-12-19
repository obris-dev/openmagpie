"""OpenBower, the only code that knows it: `services/client.py` (every call
to its API; its errors in `exceptions.py`), `services/signals/` (its
signals for an account, every refusal translated), `services/signal_push.py`
(a push to a signal, what a step hands a target to), `push_protocol.py` (the
push's wire format, translated both ways, under `SignalPush`), `api.py` (what
those refusals answer over HTTP), `columns.py` (our item fields in its column
terms) and `operations/check.py` (an OpenBower connection's check)."""
