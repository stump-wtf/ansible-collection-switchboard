# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.tvdinner.switchboard.plugins.modules import webhook_rules
import helpers
from helpers import WEBHOOK

RULES_PARAMS = {
    'webhook_id': 'w1',
    'rules': [],
    'default_action': None,
    'params': None,
    'clear_params': False,
}

SMALL_RULE = {
    'id': 'review-small',
    'name': 'small ones',
    'expr': '.kind == "pull_request"',
    'action': {'queue': 'review-small', 'endpoints': ['e1']},
}

STORED = {
    'webhook_id': 'w1',
    'source_type': 'generic',
    'target_queue': 'forge',
    'rules': [dict(SMALL_RULE)],
    'default_action': {'drop': True},
    'params': {'actors': ['joe']},
    'grant': {'queues': ['review-small'], 'endpoints': ['e1']},
}


def run(monkeypatch, params, stored=STORED, check_mode=False):
    mod, res = helpers.make_module({**RULES_PARAMS, **params}, check_mode=check_mode)
    client = helpers.install_module(monkeypatch, webhook_rules, mod)
    client.get_webhook.return_value = WEBHOOK
    client.get_webhook_rules.return_value = stored
    helpers.run(webhook_rules)
    return client, res


class TestIdempotence:
    def test_identical_rules_change_nothing(self, monkeypatch):
        same = {'rules': [SMALL_RULE], 'default_action': {'drop': True}, 'params': {'actors': ['joe']}}
        client, res = run(monkeypatch, same)
        assert res['exit']['changed'] is False
        client.set_webhook_rules.assert_not_called()

    def test_a_minted_id_and_a_dropped_false_flag_are_not_a_change(self, monkeypatch):
        declared = {'expr': '.kind == "pull_request"',
                    'action': {'queue': 'review-small', 'endpoints': ['e1'], 'once': False}}
        client, res = run(monkeypatch, {'rules': [declared]})
        assert res['exit']['changed'] is False
        client.set_webhook_rules.assert_not_called()

    def test_another_order_is_a_change(self, monkeypatch):
        second = {'id': 'rest', 'expr': 'true', 'action': {'drop': True}}
        client, res = run(monkeypatch, {'rules': [second, SMALL_RULE]},
                          stored=dict(STORED, rules=[SMALL_RULE, second]))
        assert res['exit']['changed'] is True
        client.set_webhook_rules.assert_called_once()

    def test_a_changed_expr_is_a_change(self, monkeypatch):
        client, res = run(monkeypatch, {'rules': [dict(SMALL_RULE, expr='.kind == "issues"')]})
        assert res['exit']['changed'] is True
        client.set_webhook_rules.assert_called_once_with(
            'w1', {'rules': [SMALL_RULE | {'expr': '.kind == "issues"'}],
                   'default_action': {'drop': True}})

    def test_clearing_params(self, monkeypatch):
        client, res = run(monkeypatch, {'rules': [SMALL_RULE], 'clear_params': True})
        assert res['exit']['changed'] is True
        client.set_webhook_rules.assert_called_once_with(
            'w1', {'rules': [SMALL_RULE], 'default_action': {'drop': True}, 'params': None})

    def test_params_already_empty_is_not_a_change(self, monkeypatch):
        client, res = run(monkeypatch, {'rules': [SMALL_RULE], 'clear_params': True}, stored=dict(STORED, params=None))
        assert res['exit']['changed'] is False

    def test_check_mode_saves_nothing(self, monkeypatch):
        client, res = run(monkeypatch, {'rules': []}, check_mode=True)
        assert res['exit']['changed'] is True
        client.set_webhook_rules.assert_not_called()


class TestValidation:
    @pytest.mark.parametrize('bad', [
        {'expr': 'true', 'action': {'queue': 'q', 'drop': True}},
        {'expr': 'true', 'action': {}},
        {'expr': 'true'},
        {'action': {'drop': True}},
        {'expr': 'true', 'action': 'drop'},
    ])
    def test_a_malformed_rule_fails_before_any_write(self, monkeypatch, bad):
        mod, res = helpers.make_module({**RULES_PARAMS, 'rules': [bad]})
        client = helpers.install_module(monkeypatch, webhook_rules, mod)
        client.get_webhook.return_value = WEBHOOK
        client.get_webhook_rules.return_value = STORED

        with pytest.raises(SystemExit):
            helpers.run(webhook_rules)

        assert 'Invalid rules' in res['fail']['msg']
        client.set_webhook_rules.assert_not_called()

    def test_an_unknown_webhook_fails(self, monkeypatch):
        mod, res = helpers.make_module({**RULES_PARAMS, 'rules': [SMALL_RULE]})
        client = helpers.install_module(monkeypatch, webhook_rules, mod)
        client.get_webhook.return_value = None

        with pytest.raises(SystemExit):
            helpers.run(webhook_rules)

        assert 'not found' in res['fail']['msg']
        client.get_webhook_rules.assert_not_called()

    def test_an_api_refusal_is_the_task_failure(self, monkeypatch):
        from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError

        mod, res = helpers.make_module({**RULES_PARAMS, 'rules': []})
        client = helpers.install_module(monkeypatch, webhook_rules, mod)
        client.get_webhook.return_value = WEBHOOK
        client.get_webhook_rules.return_value = STORED
        refused = SwitchboardError('API error (403): a queue outside the grant', status_code=403)
        client.set_webhook_rules.side_effect = refused

        with pytest.raises(SystemExit):
            helpers.run(webhook_rules)

        assert 'outside the grant' in res['fail']['msg']
