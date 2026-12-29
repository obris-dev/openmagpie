"""What an LLM connection's check, and a run that couldn't reach its LLM,
say to a person: the one place these words live, so a check and a run
describe the same server the same way."""

KEY_REFUSED = "The LLM at {server} didn't accept this key."
KEY_NEEDED = "The LLM at {server} needs an API key."
NOT_THE_API = "{server} answered, but not as an OpenAI-compatible API. Check the address; it usually ends in /v1."
NO_API = "{server} has no OpenAI-compatible API. Check the address; it usually ends in /v1."
REDIRECTS = "{server} redirects to {location}. Check the address."
NOT_CALLABLE = "{server} isn't an address this server can call. Check it."
BLOCKED = "This server can't connect to {server}: {reason}."
OTHER = "The LLM at {server} answered {status}. Try again in a moment."
REFUSED = "The LLM at {server} answered {status}: {said}. Check the connection's settings."
REFUSED_BARE = "The LLM at {server} answered {status}. Check the connection's address and key."
UNREACHABLE = (
    "Can't reach an LLM at {server}. Check the address is how this server reaches it "
    "(in Docker, an LLM on this machine is host.docker.internal)."
)
SLOW = "{server} took over {seconds:g}s to list its models. Try again in a moment."
MODEL_NOT_SERVED = "{server} doesn't serve {model}. Pick one of its models."
TOO_BIG = (
    "{server} answered with more than {size} MB, or too slowly, so it isn't an LLM's model list. Check the address."
)
# Why an address that passed the saved-address check still can't be called.
RESOLVES_BLOCKED = "it resolves to a blocked address"
