# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
from unittest.mock import MagicMock

from ansible_collections.tvdinner.switchboard.plugins.modules import webhook_routes
import helpers
from helpers import ACTIVE_ENDPOINT, OTHER_ENDPOINT, REVOKED_ENDPOINT, WEBHOOK

PARAMS = {'webhook_id': 'w1', 'routes': [], 'purge': True}


def run(monkeypatch, params, current, check_mode=False):
    mod, res = helpers.make_module({**PARAMS, **params}, check_mode=check_mode)
    client = helpers.install_module(monkeypatch, webhook_routes, mod)
    client.get_webhook.return_value = WEBHOOK
    client.list_webhook_routes.return_value = current
    client.find_endpoint.side_effect = lambda ref: {
        'e1': ACTIVE_ENDPOINT, 'review-qwen-abc123': ACTIVE_ENDPOINT,
        'e2': OTHER_ENDPOINT, 'other-def456': OTHER_ENDPOINT}.get(ref)
    helpers.run(webhook_routes)
    return client, res


def route(endpoint_id, when='2026-12-19T00:00:00Z'):
    return {'target_endpoint_id': endpoint_id, 'granted_at': when}


class TestRoutes:
    def test_the_same_set_changes_nothing(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': ['e1', 'other-def456']}, [route('e2'), route('e1')])
        assert res['exit']['changed'] is False
        client.add_webhook_route.assert_not_called()
        client.remove_webhook_route.assert_not_called()

    def test_slugs_resolve_to_ids_and_duplicates_collapse(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': ['review-qwen-abc123', 'e1']}, [route('e2')])
        assert res['exit']['changed'] is True
        client.add_webhook_route.assert_called_once_with('w1', 'e1')

    def test_purge_removes_an_undeclared_route(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': ['e1']}, [route('e1'), route('e2')])
        assert res['exit']['removed'] == ['e2']
        client.remove_webhook_route.assert_called_once_with('w1', 'e2')
        client.add_webhook_route.assert_not_called()

    def test_without_purge_an_undeclared_route_stays(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': ['e1'], 'purge': False}, [route('e2')])
        assert res['exit']['removed'] == []
        client.remove_webhook_route.assert_not_called()

    def test_check_mode_changes_nothing(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': ['e1']}, [route('e2')], check_mode=True)
        assert res['exit']['changed'] is True
        client.add_webhook_route.assert_not_called()
        client.remove_webhook_route.assert_not_called()

    def test_an_empty_list_removes_every_route(self, monkeypatch):
        client, res = run(monkeypatch, {'routes': []}, [route('e1')])
        assert res['exit']['changed'] is True
        client.remove_webhook_route.assert_called_once_with('w1', 'e1')


class TestRefusals:
    def test_an_unknown_endpoint_fails_before_any_write(self, monkeypatch):
        mod, res = helpers.make_module({**PARAMS, 'routes': ['nope']})
        client = helpers.install_module(monkeypatch, webhook_routes, mod)
        client.get_webhook.return_value = WEBHOOK
        client.find_endpoint.return_value = None

        with pytest.raises(SystemExit):
            helpers.run(webhook_routes)

        assert "Endpoint 'nope' not found" in res['fail']['msg']
        client.add_webhook_route.assert_not_called()

    def test_a_revoked_endpoint_cannot_be_routed_to(self, monkeypatch):
        client = MagicMock()
        client.find_endpoint.return_value = REVOKED_ENDPOINT
        with pytest.raises(ValueError) as caught:
            webhook_routes.resolve(client, ['old'])
        assert 'revoked' in str(caught.value)

    def test_an_unknown_webhook_fails(self, monkeypatch):
        mod, res = helpers.make_module({**PARAMS, 'routes': ['e1']})
        client = helpers.install_module(monkeypatch, webhook_routes, mod)
        client.get_webhook.return_value = None

        with pytest.raises(SystemExit):
            helpers.run(webhook_routes)

        assert 'not found' in res['fail']['msg']
