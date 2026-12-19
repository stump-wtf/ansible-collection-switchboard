# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

"""Shared harness for the module tests: a fake AnsibleModule and client."""

from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import MagicMock

BASE_PARAMS = {
    'api_url': 'https://sb.example.com',
    'access_token': 'test-token',
    'validate_certs': True,
    'timeout': 30,
}

ACTIVE_ENDPOINT = {
    'id': 'e1',
    'slug': 'review-qwen-abc123',
    'agent_name': 'review-qwen',
    'state': 'active',
    'queues': ['review-small'],
    'verbs': ['claim', 'claim_next', 'complete', 'fail', 'heartbeat', 'list_todos'],
    'default_lease_ttl_seconds': None,
}

OTHER_ENDPOINT = {
    'id': 'e2',
    'slug': 'other-def456',
    'agent_name': 'other',
    'state': 'active',
    'queues': ['inbox'],
    'verbs': ['list_todos'],
    'default_lease_ttl_seconds': None,
}

REVOKED_ENDPOINT = {
    'id': 'e3',
    'slug': 'old-ghi789',
    'agent_name': 'old',
    'state': 'revoked',
    'queues': ['inbox'],
    'verbs': [],
}

WEBHOOK = {
    'webhook_id': 'w1',
    'endpoint_id': 'e1',
    'endpoint_slug': 'review-qwen-abc123',
    'endpoint_state': 'active',
    'agent_name': 'review-qwen',
    'source_type': 'generic',
    'target_queue': 'review-small',
    'rule_count': 0,
}


def make_module(params, check_mode=False, argument_spec=None, **module_kwargs):
    m = MagicMock()
    m.params = {**BASE_PARAMS, **params}
    m.check_mode = check_mode
    m._diff = False
    results = {'exit': {}, 'fail': {}}

    def _exit(**kw):
        results['exit'].update(kw)
        raise SystemExit(0)

    m.exit_json.side_effect = _exit

    def _fail(**kw):
        results['fail'].update(kw)
        raise SystemExit(1)

    m.fail_json.side_effect = _fail
    return m, results


def install_module(monkeypatch, module, mod):
    """Patch a module's AnsibleModule and client factory; return the fake client."""
    client = MagicMock()
    monkeypatch.setattr(module, 'AnsibleModule', lambda **kwargs: mod)
    monkeypatch.setattr(module, 'get_client_from_module', lambda m: client)
    return client


def run(module):
    """Run a module's run_module() the way Ansible does: exit_json ends it."""
    try:
        module.run_module()
    except SystemExit as e:
        if e.code not in (0, None):
            raise
