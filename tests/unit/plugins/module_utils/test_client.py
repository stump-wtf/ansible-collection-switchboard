# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import (
    SwitchboardClient,
    SwitchboardError,
    SwitchboardNotFoundError,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    normalize_action,
    normalize_rules,
)


class FakeResponse(object):
    def __init__(self, body, code=200):
        self.body = body
        self.code = code

    def read(self):
        return self.body

    def getcode(self):
        return self.code


def _client_error(body, code):
    import json

    from ansible.module_utils.six.moves.urllib.error import HTTPError

    client = SwitchboardClient('https://sb.example.com', 'tok')
    error = HTTPError('https://sb.example.com/api/v1/endpoints/x', code, 'err', {},
                      None)
    error.read = lambda: json.dumps(body).encode('utf-8')
    return client, error


class TestClient:
    def test_base_url_carries_the_api_prefix(self):
        client = SwitchboardClient('https://sb.example.com/', 'tok')
        assert client.base_url == 'https://sb.example.com/api/v1'

    def test_sends_the_operator_token_as_a_bearer(self):
        client = SwitchboardClient('https://sb.example.com', 'tok')
        assert client._auth_headers() == {'Authorization': 'Bearer tok'}

    def test_error_message_reads_the_api_error_field(self):
        client, error = _client_error({'error': 'endpoint is already revoked', 'code': 'conflict'}, 409)
        parsed = {'error': 'endpoint is already revoked'}
        assert client._error_message(parsed, b'', error) == 'endpoint is already revoked'

    def test_error_message_reads_a_problem_detail(self):
        client, error = _client_error({'title': 'Unauthorized', 'detail': 'token expired'}, 401)
        assert client._error_message({'detail': 'token expired'}, b'', error) == 'token expired'

    def test_a_404_raises_not_found(self):
        client, error = _client_error({'error': 'nope'}, 404)

        def open(**kwargs):
            raise error

        client._request.open = open
        with pytest.raises(SwitchboardNotFoundError) as caught:
            client.request('GET', '/endpoints/none')
        assert 'nope' in str(caught.value)

    def test_ok_not_found_turns_a_404_into_none(self):
        client, error = _client_error({'error': 'nope'}, 404)

        def open(**kwargs):
            raise error

        client._request.open = open
        assert client.request('GET', '/endpoints/none', ok_not_found=True) is None

    def test_an_api_error_carries_its_status(self):
        client, error = _client_error({'error': 'forbidden'}, 403)

        def open(**kwargs):
            raise error

        client._request.open = open
        with pytest.raises(SwitchboardError) as caught:
            client.request('GET', '/endpoints')
        assert caught.value.status_code == 403

    def test_webhooks_unwrap_their_envelope(self, monkeypatch):
        client = SwitchboardClient('https://sb.example.com', 'tok')
        monkeypatch.setattr(client, 'request', lambda *a, **k: {'webhooks': [{'webhook_id': 'w1'}]})
        assert client.list_webhooks() == [{'webhook_id': 'w1'}]

    def test_queues_unwrap_their_envelope(self, monkeypatch):
        client = SwitchboardClient('https://sb.example.com', 'tok')
        monkeypatch.setattr(client, 'request', lambda *a, **k: {'queues': [{'queue': 'review', 'paused': False}]})
        assert client.find_queue('review') == {'queue': 'review', 'paused': False}
        assert client.find_queue('other') is None

    def test_find_endpoint_matches_slug_or_id(self, monkeypatch):
        client = SwitchboardClient('https://sb.example.com', 'tok')
        monkeypatch.setattr(client, 'request', lambda *a, **k: [
            {'id': 'e1', 'slug': 'review-qwen-abc'}, {'id': 'e2', 'slug': 'other'}])
        assert client.find_endpoint('review-qwen-abc')['id'] == 'e1'
        assert client.find_endpoint('e2')['id'] == 'e2'
        assert client.find_endpoint('missing') is None

    def test_pause_sends_the_reason_and_resume_sends_none(self, monkeypatch):
        client = SwitchboardClient('https://sb.example.com', 'tok')
        calls = []
        monkeypatch.setattr(client, 'request', lambda *a, **k: calls.append((a, k)))
        client.set_queue_paused('review', True, 'rebuilding')
        client.set_queue_paused('review', False)
        assert calls[0] == (('POST', '/queues/review/pause'), {'data': {'reason': 'rebuilding'}})
        assert calls[1] == (('POST', '/queues/review/resume'), {'data': None})


class TestNormalization:
    def test_false_flags_and_none_are_dropped(self):
        assert normalize_action({'queue': 'q', 'exclusive': False, 'once': None}) == {'queue': 'q'}

    def test_true_flags_are_kept(self):
        assert normalize_action({'drop': True}) == {'drop': True}

    def test_rules_keep_order_and_their_expr(self):
        rules = [{'id': 'a', 'expr': 'true', 'action': {'drop': True}},
                 {'expr': '.x == 1', 'action': {'queue': 'q', 'endpoints': ['e1']}}]
        normalized = normalize_rules(rules)
        assert [r['expr'] for r in normalized] == ['true', '.x == 1']
        assert normalized[1]['action'] == {'queue': 'q', 'endpoints': ['e1']}


def test_errors_are_the_shared_client_errors():
    assert issubclass(SwitchboardNotFoundError, SwitchboardError)
