#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: webhook_rules_test
short_description: Dry-run a Switchboard webhook's routing rules
description:
    - Evaluates a webhook's routing rules against a sample payload or one of its stored deliveries.
    - Saves nothing. Use it to see where a delivery would go before declaring the rules with
      M(tvdinner.switchboard.webhook_rules).
    - With O(rules), O(default_action) or O(params) set, evaluates those candidates instead of the
      stored configuration.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    webhook_id:
        description: The webhook whose rules are evaluated.
        type: str
        required: true
    payload:
        description:
            - A sample payload, routed as if it had just arrived and been verified.
            - Mutually exclusive with O(event_id).
        type: json
    headers:
        description: The headers the sample arrived with, for example the event name.
        type: dict
    event_id:
        description: A stored delivery of this webhook, by its event id.
        type: int
    rules:
        description: Candidate rules to evaluate in place of the stored ones.
        type: list
        elements: dict
    default_action:
        description: Candidate default action.
        type: dict
    params:
        description: Candidate params.
        type: dict
'''

EXAMPLES = r'''
- name: See where a sample pull request event would go
  tvdinner.switchboard.webhook_rules_test:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    webhook_id: "{{ forge.webhooks[0].webhook_id }}"
    headers:
      X-Gitea-Event: pull_request
    payload:
      action: review_requested
      pull_request:
        number: 42
        labels: [{name: size/l}]
  register: verdict

- name: Assert it was routed, not dropped
  ansible.builtin.assert:
    that:
      - not verdict.decision.drop
      - verdict.decision.queue == "review-large"
'''

RETURN = r'''
decision:
    description: Where the delivery would go.
    returned: always
    type: dict
    contains:
        disposition:
            description: C(routed), C(dropped) or C(faulted).
            type: str
        drop:
            description: Whether it would be dropped.
            type: bool
        queue:
            description: The queue it would land in.
            type: str
        endpoints:
            description: The endpoint ids it would be delivered to.
            type: list
            elements: str
        faulted:
            description: Whether a rule faulted, which blocks delivery.
            type: bool
trace:
    description: Which rules matched, in order.
    returned: always
    type: dict
work_order:
    description: The work order a routed delivery would carry.
    returned: when the routing action sets work_order
    type: dict
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    get_client_from_module,
    json_value,
    switchboard_argument_spec,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError


def run_module():
    argument_spec = switchboard_argument_spec()
    argument_spec.update(
        webhook_id=dict(type='str', required=True),
        payload=dict(type='json'),
        headers=dict(type='dict'),
        event_id=dict(type='int'),
        rules=dict(type='list', elements='dict'),
        default_action=dict(type='dict'),
        params=dict(type='dict'),
    )

    mutually_exclusive = [('payload', 'event_id')]
    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        mutually_exclusive=mutually_exclusive,
        required_one_of=mutually_exclusive,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        webhook_id = module.params['webhook_id']
        if client.get_webhook(webhook_id) is None:
            module.fail_json(msg="Webhook '{0}' not found".format(webhook_id), **result)

        body = {}
        for key in ('payload', 'headers', 'event_id', 'rules', 'default_action', 'params'):
            if module.params.get(key) is not None:
                body[key] = module.params[key]
        for key in ('payload', 'rules'):
            if key in body:
                body[key] = json_value(body[key])
        outcome = client.test_webhook_rules(webhook_id, body)
        for key in ('decision', 'trace', 'work_order', 'once_key'):
            if outcome.get(key) is not None:
                result[key] = outcome[key]
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
