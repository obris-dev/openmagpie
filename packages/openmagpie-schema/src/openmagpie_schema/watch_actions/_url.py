"""One exact-match restore of a masked URL, for the HTTP delivery kinds
(webhook, bower); the structural check and `url_origin` are
`openmagpie_schema.urls`."""

from ..masking import redact_url


def restore_masked_url(submitted: str, prior_url: str | None) -> str:
    """The URL to keep on an edit: the prior one only when the operator sent
    back precisely the masked form shown for it (`redact_url(prior)`), not
    one that merely looks masked, so a real URL ending in `/***` is kept."""
    if prior_url is not None and submitted == redact_url(prior_url):
        return prior_url
    return submitted
