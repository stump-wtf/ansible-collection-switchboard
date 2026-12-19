#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: webhook_rules
short_description: Declare a Switchboard webhook's routing rules
description:
    - Replaces a webhook's whole routing configuration, the ordered jq rules, the default action
      and the params, so that it matches what is declared here.
    - Rules are evaluated in order over the routing envelope and the first match decides. An
      action is a queue, with the endpoints to deliver to, or a drop.
    - Switchboard validates the rules against the grant and dry-runs them on recent deliveries
      before saving. A rule that faults there fails the task and keeps the previous configuration.
    - O(rules) is the complete list. An empty list removes every rule.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    webhook_id:
        description: The webhook whose rules are declared.
        type: str
        required: true
    rules:
        description:
            - The complete ordered list of routing rules.
            - Each rule has C(expr) and C(action), and may carry C(id) and C(name).
            - C(action) is a dict with C(queue) and C(endpoints), or C(drop=true). A queue action
              may also set C(exclusive), C(once) and C(work_order).
            - C(endpoints) are endpoint ids.
        type: list
        elements: dict
        required: true
    default_action:
        description:
            - Where a delivery that matches no rule goes. The same shape as a rule's C(action).
            - Absent keeps the stored default action.
        type: dict
    params:
        description:
            - Values bound as C($params) in every rule.
            - Absent keeps the stored params.
        type: dict
    clear_params:
        description:
            - Remove the stored params.
            - Ignored when O(params) is set.
        type: bool
        default: false
'''

EXAMPLES = r'''
- name: Route pull requests by size label
  tvdinner.switchboard.webhook_rules:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    webhook_id: "{{ forge.webhooks[0].webhook_id }}"
    rules:
      - id: review-small
        name: size/S and size/M pull requests go to the small reviewer
        expr: >-
          ([.payload.pull_request.labels[]?.name | ascii_downcase] | any(. == "size/s" or . == "size/m"))
          and .kind == "pull_request" and .payload.action == "review_requested"
        action:
          queue: review-small
          endpoints: ["{{ small_reviewer.endpoint.id }}"]
      - id: drop-rest
        expr: "true"
        action: {drop: true}
    params:
      cairn_actors: [joe@example.com]

- name: Remove every rule
  tvdinner.switchboard.webhook_rules:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    webhook_id: "{{ forge.webhooks[0].webhook_id }}"
    rules: []
'''

RETURN = r'''
rules:
    description: The stored routing configuration after the run.
    returned: always, except in check mode when it would change
    type: dict
    contains:
        webhook_id:
            description: The webhook's id.
            type: str
        rules:
            description: The ordered routing rules.
            type: list
            elements: dict
        default_action:
            description: Where a delivery that matches no rule goes.
            type: dict
        params:
            description: Values bound as C($params) in every rule.
            type: dict
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    get_client_from_module,
    normalize_action,
    normalize_rule,
    normalize_rules,
    switchboard_argument_spec,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError


def declared_action(action):
    """Validate one action and return it without empty values."""
    if not isinstance(action, dict):
        raise ValueError('an action must be a dict')
    has_queue = bool(action.get('queue'))
    drops = action.get('drop') is True
    if has_queue == drops:
        raise ValueError('an action is exactly one of a queue or drop=true')
    cleaned = {}
    for key, value in action.items():
        if value is None or value is False:
            continue
        cleaned[key] = value
    return cleaned


def declared_configuration(module, current):
    """Build the PUT body from the module's parameters."""
    rules = []
    for index, rule in enumerate(module.params['rules']):
        if not isinstance(rule, dict) or not rule.get('expr'):
            raise ValueError('rule {0} has no expr'.format(index))
        if not isinstance(rule.get('action'), dict):
            raise ValueError('rule {0} has no action'.format(index))
        entry = {}
        for key in ('id', 'name'):
            if rule.get(key) is not None:
                entry[key] = rule[key]
        entry['expr'] = rule['expr']
        entry['action'] = declared_action(rule['action'])
        rules.append(entry)

    body = {'rules': rules}
    default_action = module.params['default_action']
    body['default_action'] = declared_action(
        default_action if default_action is not None else (current or {}).get('default_action') or {})
    if module.params['params'] is not None:
        body['params'] = module.params['params']
    elif module.params['clear_params']:
        body['params'] = None
    return body


def rule_matches(declared, stored):
    """Compare one declared rule with its stored counterpart.

    A rule declared without an id gets one minted on save, and one declared
    without a name keeps whatever name it had. Neither is a change.
    """
    stored = normalize_rule(dict(stored))
    for key in ('id', 'name'):
        if key not in declared:
            stored.pop(key, None)
    return declared == stored


def configuration_differs(declared_body, current):
    """Return True when the PUT body says something other than what is stored."""
    current = current or {}
    declared_rules = normalize_rules(declared_body['rules'])
    stored_rules = normalize_rules(current.get('rules'))
    if len(declared_rules) != len(stored_rules):
        return True
    if not all(rule_matches(d, s) for d, s in zip(declared_rules, stored_rules)):
        return True
    if normalize_action(declared_body['default_action']) != normalize_action(current.get('default_action')):
        return True
    if 'params' in declared_body:
        return (declared_body.get('params') or {}) != (current.get('params') or {})
    return False


def run_module():
    argument_spec = switchboard_argument_spec()
    argument_spec.update(
        webhook_id=dict(type='str', required=True),
        rules=dict(type='list', elements='dict', required=True),
        default_action=dict(type='dict'),
        params=dict(type='dict'),
        clear_params=dict(type='bool', default=False),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        webhook_id = module.params['webhook_id']
        if client.get_webhook(webhook_id) is None:
            module.fail_json(msg="Webhook '{0}' not found".format(webhook_id), **result)
        current = client.get_webhook_rules(webhook_id)
        try:
            body = declared_configuration(module, current)
        except (ValueError, TypeError) as e:
            module.fail_json(msg='Invalid rules: {0}'.format(e), **result)

        changed = configuration_differs(body, current)
        result['changed'] = changed

        if not changed:
            result['rules'] = current
            module.exit_json(**result)
        if module.check_mode:
            module.exit_json(**result)

        result['rules'] = client.set_webhook_rules(webhook_id, body)
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
