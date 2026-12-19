# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest
from unittest.mock import MagicMock

from ansible_collections.tvdinner.switchboard.plugins.modules import endpoint
import helpers
from helpers import ACTIVE_ENDPOINT, OTHER_ENDPOINT, REVOKED_ENDPOINT

VENDED = {
    'agent_name': 'review-qwen',
    'slug': 'review-qwen-abc123',
    'mcp_url': 'https://sb.example.com/mcp/review-qwen-abc123',
    'token': 'sbk_secret',
    'queue': 'review-small',
    'verbs': ['claim', 'list_todos'],
    'webhook': {'webhook_id': 'w1', 'ingest_url': 'https://sb.example.com/webhooks/w/t', 'trust_mode': 'token'},
}


class TestVend:
    def test_mints_and_returns_the_credential_once(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': ['todo'], 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = []
        client.vend_endpoint.return_value = VENDED
        client.find_endpoint.return_value = ACTIVE_ENDPOINT

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        assert res['exit']['token'] == 'sbk_secret'
        assert res['exit']['mcp_url'] == VENDED['mcp_url']
        assert res['exit']['webhook'] == VENDED['webhook']
        client.vend_endpoint.assert_called_once_with(
            {'name': 'review-qwen', 'queue': 'review-small', 'verbs': ['todo']})

    def test_check_mode_mints_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': None},
                                       check_mode=True)
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = []

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        assert 'token' not in res['exit']
        client.vend_endpoint.assert_not_called()


class TestExisting:
    def test_an_unchanged_endpoint_changes_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': ['claim'], 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['changed'] is False
        assert 'token' not in res['exit']
        client.edit_endpoint.assert_not_called()
        client.widen_endpoint_scope.assert_not_called()

    def test_edits_a_different_lease(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': 3600})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        client.edit_endpoint.assert_called_once_with('review-qwen-abc123', 3600)

    def test_a_preset_is_taken_as_already_granted(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': ['todo'], 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['changed'] is False, 'a preset is never among the listed verbs'
        client.widen_endpoint_scope.assert_not_called()

    def test_widens_in_a_missing_queue_and_verb(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-large', 'state': 'present',
                                        'verbs': ['claim', 'release'], 'replay_targets': None,
                                        'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        client.widen_endpoint_scope.assert_called_once_with(
            'review-qwen-abc123',
            {'add_webhook_queues': ['review-large'], 'add_scope_verbs': ['release'], 'confirm': True},
        )

    def test_check_mode_widens_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-large', 'state': 'present',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': 3600},
                                       check_mode=True)
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        client.edit_endpoint.assert_not_called()
        client.widen_endpoint_scope.assert_not_called()


class TestRevoked:
    def test_present_on_a_revoked_name_fails(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'old', 'queue': 'inbox', 'state': 'present',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [REVOKED_ENDPOINT]

        with pytest.raises(SystemExit):
            helpers.run(endpoint)

        assert 'revoked' in res['fail']['msg']
        client.vend_endpoint.assert_not_called()

    def test_absent_revokes_an_active_endpoint(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': None, 'state': 'absent',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT]
        client.find_endpoint.return_value = dict(ACTIVE_ENDPOINT, state='revoked')

        helpers.run(endpoint)

        assert res['exit']['changed'] is True
        assert res['exit']['endpoint']['state'] == 'revoked'
        client.revoke_endpoint.assert_called_once_with('review-qwen-abc123')

    def test_absent_on_a_revoked_or_missing_endpoint_changes_nothing(self, monkeypatch):
        for endpoints in ([], [REVOKED_ENDPOINT]):
            mod, res = helpers.make_module({'name': 'old', 'queue': None, 'state': 'absent',
                                            'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': None})
            client = helpers.install_module(monkeypatch, endpoint, mod)
            client.list_endpoints.return_value = endpoints

            helpers.run(endpoint)

            assert res['exit']['changed'] is False
            client.revoke_endpoint.assert_not_called()


class TestLookup:
    def test_prefers_the_active_endpoint_of_two_with_one_name(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-qwen', 'queue': 'review-small', 'state': 'present',
                                        'verbs': None, 'replay_targets': None, 'default_lease_ttl_seconds': None})
        client = helpers.install_module(monkeypatch, endpoint, mod)
        client.list_endpoints.return_value = [dict(REVOKED_ENDPOINT, agent_name='review-qwen'), ACTIVE_ENDPOINT]

        helpers.run(endpoint)

        assert res['exit']['endpoint']['id'] == 'e1'
        client.vend_endpoint.assert_not_called()

    def test_unrelated_endpoints_do_not_match(self, monkeypatch):
        client = MagicMock()
        client.list_endpoints.return_value = [OTHER_ENDPOINT]
        assert endpoint.find_by_name(client, 'review-qwen') is None
