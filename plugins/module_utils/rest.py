# -*- coding: utf-8 -*-
# Copyright: (c) 2024-2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)
#
# The REST client and shared helpers tvdinner.core ships, carried here so
# this collection installs alone. Keep behaviour identical to that file.

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.urls import Request
from ansible.module_utils.six.moves.urllib.error import HTTPError, URLError
from ansible.module_utils.six.moves.urllib.parse import urlencode

# Auth styles supported by RESTClient.
AUTH_TOKEN = 'token'      # Authorization: token <value>  (Gitea)
AUTH_BEARER = 'bearer'    # Authorization: Bearer <value> (most APIs)
AUTH_HEADER = 'header'    # custom header name/value pair (e.g. X-API-Key)
AUTH_NONE = 'none'        # no authentication


class TVDinnerError(Exception):
    """Structured API error carrying the HTTP status code and parsed body."""

    def __init__(self, message, status_code=None, response=None):
        super(TVDinnerError, self).__init__(message)
        self.status_code = status_code
        self.response = response


class TVDinnerNotFoundError(TVDinnerError):
    """The requested resource does not exist (HTTP 404)."""


class RESTClient(object):
    """Generic JSON REST client, the same one tvdinner.core ships.

    Base URL joining, query params, JSON encode/decode, timeout, TLS
    verification and error mapping. Modules decide when to call; the client
    never mutates on its own. It is carried here so the collection installs
    without tvdinner.core and its seven collection dependencies.

    Subclasses add product-specific endpoint methods on top of C(request).
    Override C(_auth_headers) for unusual auth schemes and C(_error_message)
    for APIs whose error bodies use a different shape.
    """

    def __init__(self, url, token=None, auth_style=AUTH_BEARER,
                 auth_header_name=None, validate_certs=True, timeout=30):
        self.base_url = url.rstrip('/')
        self.token = token
        self.auth_style = auth_style
        self.auth_header_name = auth_header_name
        self.validate_certs = validate_certs
        self.timeout = timeout
        if auth_style == AUTH_HEADER and not auth_header_name:
            raise TVDinnerError('auth_header_name is required for header auth')
        self._request = Request(use_netrc=False)

    def _auth_headers(self):
        """Return auth headers for the configured auth style."""
        if self.auth_style == AUTH_NONE or not self.token:
            return {}
        if self.auth_style == AUTH_TOKEN:
            return {'Authorization': 'token {0}'.format(self.token)}
        if self.auth_style == AUTH_HEADER:
            return {self.auth_header_name: self.token}
        return {'Authorization': 'Bearer {0}'.format(self.token)}

    def _error_message(self, parsed, body, error):
        """Extract a human-readable message from an HTTP error response.

        Args:
            parsed: JSON-decoded body (any type), or None when not JSON.
            body: raw response bytes (may be empty).
            error: the underlying HTTPError.
        """
        message = None
        if isinstance(parsed, dict):
            message = parsed.get('message') or parsed.get('error') or parsed.get('errors')
        if not message:
            message = to_native(body, errors='surrogate_or_replace') if body else str(error)
        return message

    def request(self, method, endpoint, data=None, params=None,
                basic_auth=None, headers=None, ok_not_found=False):
        """Perform an HTTP request and return the parsed JSON body.

        Args:
            method: HTTP method (GET, POST, PUT, DELETE, PATCH).
            endpoint: API path, appended to the base URL.
            data: request body, JSON-encoded when not None.
            params: dict of query-string parameters. None values are dropped;
                list values repeat the key (C(?a=1&a=2)).
            basic_auth: optional C((user, password)) tuple; switches the
                request to HTTP Basic auth and drops the token header.
            headers: extra headers merged over the default set.
            ok_not_found: when True, a 404 returns None instead of raising.

        Returns:
            Parsed JSON response, or None for 204/empty bodies and 404s
            with C(ok_not_found).

        Raises:
            TVDinnerNotFoundError: on 404 (unless C(ok_not_found)).
            TVDinnerError: on any other API or connection error, or when a
                successful response is not valid JSON.
        """
        url = '{0}{1}'.format(self.base_url, endpoint)
        if params:
            params = {k: v for k, v in params.items() if v is not None}
            if params:
                url = '{0}?{1}'.format(url, urlencode(params, doseq=True))

        all_headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        if not basic_auth:
            all_headers.update(self._auth_headers())
        if headers:
            all_headers.update(headers)

        open_kwargs = dict(
            method=method,
            url=url,
            data=json.dumps(data).encode('utf-8') if data is not None else None,
            headers=all_headers,
            validate_certs=self.validate_certs,
            timeout=self.timeout,
        )
        if basic_auth:
            open_kwargs['url_username'] = basic_auth[0]
            open_kwargs['url_password'] = basic_auth[1]
            open_kwargs['force_basic_auth'] = True

        try:
            response = self._request.open(**open_kwargs)
        except HTTPError as e:
            if e.code == 404 and ok_not_found:
                return None
            body = e.read()
            try:
                parsed = json.loads(to_native(body, errors='surrogate_or_replace')) if body else None
            except (ValueError, TypeError):
                parsed = None
            error_class = TVDinnerNotFoundError if e.code == 404 else TVDinnerError
            raise error_class(
                'API error ({0}): {1}'.format(e.code, self._error_message(parsed, body, e)),
                status_code=e.code,
                response=parsed,
            )
        except URLError as e:
            raise TVDinnerError('Connection error: {0}'.format(getattr(e, 'reason', e)))
        except Exception as e:
            raise TVDinnerError('Unexpected error: {0}'.format(str(e)))

        content = response.read()
        if not content:
            return None
        try:
            return json.loads(to_native(content, errors='surrogate_or_replace'))
        except ValueError as e:
            raise TVDinnerError(
                'Invalid JSON in response ({0}): {1}'.format(response.getcode(), str(e)),
                status_code=response.getcode(),
            )


def connection_argument_spec(url_key, token_key):
    """Return the connection argument spec shared by every module.

    Each collection names its own parameters (C(gitea_url)/C(gitea_token),
    C(api_url)/C(api_key), ...) so playbooks read naturally; the shape and
    defaults stay identical everywhere.
    """
    spec = {
        url_key: dict(type='str', required=True),
        token_key: dict(type='str', required=True, no_log=True),
    }
    spec.update(
        validate_certs=dict(type='bool', default=True),
        timeout=dict(type='int', default=30),
    )
    return spec


def client_from_module(module, client_class, url_key, token_key, **kwargs):
    """Build a RESTClient subclass from module parameters.

    Args:
        module: AnsibleModule instance.
        client_class: RESTClient subclass to instantiate.
        url_key: module parameter holding the base URL.
        token_key: module parameter holding the API token.
        kwargs: extra constructor arguments (e.g. auth_style).
    """
    return client_class(
        url=module.params[url_key],
        token=module.params[token_key],
        validate_certs=module.params['validate_certs'],
        timeout=module.params['timeout'],
        **kwargs
    )


def normalize_list(value):
    """Normalize a list for idempotency comparison: sorted, deduplicated."""
    if value is None:
        return []
    return sorted(set(value))


def normalize_dict_subset(source, keys):
    """Project C(keys) out of C(source), dropping None values.

    Used to compare only the fields a module manages, ignoring
    server-populated metadata (timestamps, ids) that would make every run
    report changed.
    """
    if source is None:
        return {}
    return {k: source[k] for k in keys if source.get(k) is not None}


def calculate_diff(before, after, module):
    """Return C(changed) plus an ansible C(diff) when the module runs with --diff.

    Args:
        before: current state (dict, or None when absent).
        after: desired state (dict, or None when deleting).
        module: AnsibleModule instance (used for diff mode).

    Returns:
        Dict with C(changed), C(diff), and the before/after values.
    """
    changed = (before or {}) != (after or {})
    result = dict(
        changed=changed,
        before=before,
        after=after,
    )
    if module._diff:
        result['diff'] = dict(
            before=before,
            after=after,
        )
    return result
