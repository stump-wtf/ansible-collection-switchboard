# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json

from ansible_collections.tvdinner.switchboard.plugins.module_utils.rest import (  # noqa: F401
    calculate_diff,
    client_from_module,
    connection_argument_spec,
    normalize_list,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import (  # noqa: F401
    SwitchboardClient,
    SwitchboardError,
    SwitchboardNotFoundError,
)


def switchboard_argument_spec():
    """Return the common connection argument spec for switchboard modules."""
    return connection_argument_spec('api_url', 'access_token')


def get_client_from_module(module):
    """Create a SwitchboardClient from module params."""
    return client_from_module(module, SwitchboardClient, 'api_url', 'access_token')


def json_value(value):
    """Return an C(type=json) parameter as the JSON value it holds.

    Ansible hands a C(json) parameter to a module as the text of the JSON, and
    the client encodes what it is given. Sent as is, a payload arrives as a
    string where the server expects the object, and every rule faults.
    """
    if isinstance(value, str):
        return json.loads(value)
    return value


def normalize_rule(rule):
    """Project a rule down to the fields a playbook declares, in a stable order."""
    action = dict(rule.get('action') or {})
    normalized_action = clean_action(action)
    normalized = {}
    if rule.get('id') is not None:
        normalized['id'] = rule['id']
    if rule.get('name') is not None:
        normalized['name'] = rule['name']
    normalized['expr'] = rule.get('expr')
    normalized['action'] = normalized_action
    return normalized


def normalize_rules(rules):
    """Normalize a rule list for comparison; order is significant, so it is kept."""
    if rules is None:
        return []
    return [normalize_rule(rule) for rule in rules]


def normalize_action(action):
    """Project a default action down to the fields a playbook declares."""
    return clean_action(action or {})


def clean_action(action):
    """Drop the keys an action leaves unset: None, and flags that are false."""
    cleaned = {}
    for key, value in action.items():
        if value is None or value is False:
            continue
        cleaned[key] = value
    return cleaned
