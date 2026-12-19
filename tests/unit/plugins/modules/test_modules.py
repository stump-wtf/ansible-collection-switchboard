# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.tvdinner.switchboard.plugins.modules import (
    endpoint_info,
    queue,
    todo_push,
    webhook_info,
    webhook_rules_test,
)
import helpers
from helpers import ACTIVE_ENDPOINT, OTHER_ENDPOINT, WEBHOOK


class TestEndpointInfo:
    def test_lists_every_endpoint(self, monkeypatch):
        mod, res = helpers.make_module({'ref': None})
        client = helpers.install_module(monkeypatch, endpoint_info, mod)
        client.list_endpoints.return_value = [ACTIVE_ENDPOINT, OTHER_ENDPOINT]

        helpers.run(endpoint_info)

        assert res['exit']['endpoints'] == [ACTIVE_ENDPOINT, OTHER_ENDPOINT]
        assert res['exit']['changed'] is False

    def test_reads_one_by_ref(self, monkeypatch):
        mod, res = helpers.make_module({'ref': 'review-qwen-abc123'})
        client = helpers.install_module(monkeypatch, endpoint_info, mod)
        client.find_endpoint.return_value = ACTIVE_ENDPOINT

        helpers.run(endpoint_info)

        assert res['exit']['endpoint']['id'] == 'e1'

    def test_a_missing_ref_fails(self, monkeypatch):
        mod, res = helpers.make_module({'ref': 'nope'})
        client = helpers.install_module(monkeypatch, endpoint_info, mod)
        client.find_endpoint.return_value = None

        with pytest.raises(SystemExit):
            helpers.run(endpoint_info)

        assert "Endpoint 'nope' not found" in res['fail']['msg']


class TestWebhookInfo:
    def test_lists_and_filters_by_endpoint(self, monkeypatch):
        mod, res = helpers.make_module({'webhook_id': None, 'endpoint_ref': 'review-qwen-abc123'})
        client = helpers.install_module(monkeypatch, webhook_info, mod)
        client.list_webhooks.return_value = [WEBHOOK, dict(WEBHOOK, webhook_id='w2', endpoint_id='e2')]
        client.find_endpoint.return_value = ACTIVE_ENDPOINT
        client.find_endpoint.return_value = ACTIVE_ENDPOINT

        helpers.run(webhook_info)

        assert [w['webhook_id'] for w in res['exit']['webhooks']] == ['w1']

    def test_reads_one_webhooks_rules(self, monkeypatch):
        mod, res = helpers.make_module({'webhook_id': 'w1', 'endpoint_ref': None})
        client = helpers.install_module(monkeypatch, webhook_info, mod)
        client.get_webhook.return_value = WEBHOOK
        client.get_webhook_rules.return_value = {'rules': []}

        helpers.run(webhook_info)

        assert res['exit']['webhook']['webhook_id'] == 'w1'
        assert res['exit']['rules'] == {'rules': []}

    def test_an_unknown_webhook_fails(self, monkeypatch):
        mod, res = helpers.make_module({'webhook_id': 'w9', 'endpoint_ref': None})
        client = helpers.install_module(monkeypatch, webhook_info, mod)
        client.list_webhooks.return_value = []
        client.get_webhook.return_value = None

        with pytest.raises(SystemExit):
            helpers.run(webhook_info)

        assert "Webhook 'w9' not found" in res['fail']['msg']


class TestWebhookRulesTest:
    def test_sends_the_sample_and_returns_the_decision(self, monkeypatch):
        mod, res = helpers.make_module({'webhook_id': 'w1', 'payload': {'action': 'x'}, 'headers': None,
                                        'event_id': None, 'rules': None, 'default_action': None, 'params': None})
        client = helpers.install_module(monkeypatch, webhook_rules_test, mod)
        client.get_webhook.return_value = WEBHOOK
        client.test_webhook_rules.return_value = {
            'decision': {'disposition': 'routed', 'queue': 'review-small', 'drop': False},
            'trace': {'matched': 'review-small'},
        }

        helpers.run(webhook_rules_test)

        client.test_webhook_rules.assert_called_once_with('w1', {'payload': {'action': 'x'}})
        assert res['exit']['decision']['queue'] == 'review-small'
        assert res['exit']['changed'] is False

    def test_sends_candidates_and_omits_unset_keys(self, monkeypatch):
        mod, res = helpers.make_module({'webhook_id': 'w1', 'payload': '{"a": 1}', 'event_id': None,
                                        'rules': '[{"expr": "true", "action": {"drop": true}}]',
                                        'default_action': None, 'headers': None, 'params': None})
        client = helpers.install_module(monkeypatch, webhook_rules_test, mod)
        client.get_webhook.return_value = WEBHOOK
        client.test_webhook_rules.return_value = {'decision': {}, 'trace': {}}

        helpers.run(webhook_rules_test)

        client.test_webhook_rules.assert_called_once_with(
            'w1', {'payload': {'a': 1}, 'rules': [{'expr': 'true', 'action': {'drop': True}}]})


class TestTodoPush:
    def test_pushes_and_reports_created(self, monkeypatch):
        mod, res = helpers.make_module({'endpoint': 'review-qwen-abc123', 'title': 'look', 'queue': None,
                                        'kind': 'operator', 'payload': '{"pr": 7}', 'key': 'pr-7'})
        client = helpers.install_module(monkeypatch, todo_push, mod)
        client.find_endpoint.return_value = ACTIVE_ENDPOINT
        client.push_todo.return_value = {'id': 1, 'queue': 'review-small', 'state': 'pending', 'created': True}

        helpers.run(todo_push)

        client.push_todo.assert_called_once_with(
            'review-qwen-abc123', {'title': 'look', 'payload': {'pr': 7}, 'key': 'pr-7'})
        assert res['exit']['changed'] is True
        assert res['exit']['todo']['id'] == 1

    def test_an_idempotent_replay_is_not_a_change(self, monkeypatch):
        mod, res = helpers.make_module({'endpoint': 'e1', 'title': 'look', 'queue': 'review-small',
                                        'kind': 'review', 'payload': None, 'key': 'pr-7'})
        client = helpers.install_module(monkeypatch, todo_push, mod)
        client.find_endpoint.return_value = ACTIVE_ENDPOINT
        client.push_todo.return_value = {'id': 1, 'created': False}

        helpers.run(todo_push)

        client.push_todo.assert_called_once_with(
            'review-qwen-abc123', {'title': 'look', 'queue': 'review-small', 'kind': 'review', 'key': 'pr-7'})
        # A json parameter arrives as text and is decoded before it is sent.
        assert res['exit']['changed'] is False

    def test_check_mode_pushes_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'endpoint': 'e1', 'title': 'look', 'queue': None,
                                        'kind': 'operator', 'payload': None, 'key': None}, check_mode=True)
        client = helpers.install_module(monkeypatch, todo_push, mod)
        client.find_endpoint.return_value = ACTIVE_ENDPOINT

        helpers.run(todo_push)

        assert res['exit']['changed'] is True
        client.push_todo.assert_not_called()

    def test_a_revoked_endpoint_refuses_the_todo(self, monkeypatch):
        mod, res = helpers.make_module({'endpoint': 'e1', 'title': 'look', 'queue': None,
                                        'kind': 'operator', 'payload': None, 'key': None})
        client = helpers.install_module(monkeypatch, todo_push, mod)
        client.find_endpoint.return_value = dict(ACTIVE_ENDPOINT, state='revoked')

        with pytest.raises(SystemExit):
            helpers.run(todo_push)

        assert 'revoked' in res['fail']['msg']
        client.push_todo.assert_not_called()


class TestQueue:
    def test_pauses_with_a_reason(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-small', 'paused': True, 'reason': 'rebuilding'})
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = {'queue': 'review-small', 'paused': False}
        client.list_queues.return_value = []

        helpers.run(queue)

        client.set_queue_paused.assert_called_once_with('review-small', True, 'rebuilding')
        assert res['exit']['changed'] is True

    def test_resumes(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-small', 'paused': False, 'reason': None})
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = {'queue': 'review-small', 'paused': True}

        helpers.run(queue)

        client.set_queue_paused.assert_called_once_with('review-small', False, None)
        assert res['exit']['changed'] is True

    def test_already_in_the_wanted_state_changes_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-small', 'paused': True, 'reason': 'same'})
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = {'queue': 'review-small', 'paused': True, 'reason': 'same'}

        helpers.run(queue)

        assert res['exit']['changed'] is False
        client.set_queue_paused.assert_not_called()

    def test_a_new_reason_repauses(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-small', 'paused': True, 'reason': 'other reason'})
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = {'queue': 'review-small', 'paused': True, 'reason': 'old'}

        helpers.run(queue)

        client.set_queue_paused.assert_called_once_with('review-small', True, 'other reason')

    def test_resuming_an_unknown_queue_is_quiet_and_pauses_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'nothing', 'paused': False, 'reason': None})
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = None

        helpers.run(queue)

        assert res['exit']['changed'] is False
        client.set_queue_paused.assert_not_called()

    def test_check_mode_pauses_nothing(self, monkeypatch):
        mod, res = helpers.make_module({'name': 'review-small', 'paused': True, 'reason': None}, check_mode=True)
        client = helpers.install_module(monkeypatch, queue, mod)
        client.find_queue.return_value = {'queue': 'review-small', 'paused': False}

        helpers.run(queue)

        assert res['exit']['changed'] is True
        client.set_queue_paused.assert_not_called()
