def create_csrf_client(app):
    """Return a Flask test client pre-configured to supply valid session CSRF tokens on POST requests."""
    client = app.test_client()
    token = "test-csrf-token-ecosmart"
    with client.session_transaction() as sess:
        sess["_csrf_token"] = token

    orig_post = client.post

    def csrf_post(*args, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        if not kwargs.pop("skip_csrf", False):
            headers.setdefault("X-CSRF-Token", token)
            with client.session_transaction() as sess:
                if "_csrf_token" not in sess:
                    sess["_csrf_token"] = token
        return orig_post(*args, headers=headers, **kwargs)

    client.post = csrf_post
    return client
