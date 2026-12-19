#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: webhook_info
short_description: List Switchboard webhooks, with the routing rules of one
description:
    - List the webhooks the operator's endpoints own. Ingest URLs and signing secrets are never
      returned.
    - With O(webhook_id), also return that webhook's routing rules, default action, params and grant.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    webhook_id:
        description: A webhook's id. Absent lists webhooks only.
        type: str
    endpoint_ref:
        description:
            - Only list the webhooks owned by this endpoint, by slug or id.
            - Absent lists the webhooks of every endpoint the operator owns.
        type: str
'''

EXAMPLES = r'''
- name: Find the forge webhook and read its rules
  tvdinner.switchboard.webhook_info:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    endpoint_ref: forge-router
  register: forge

- name: Read one webhook's routing configuration
  tvdinner.switchboard.webhook_info:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    webhook_id: "{{ forge.webhooks[0].webhook_id }}"
  register: forge_rules
'''

RETURN = r'''
webhooks:
    description: The webhooks in the operator's reach.
    returned: always
    type: list
    elements: dict
    contains:
        webhook_id:
            description: The webhook's id.
            type: str
        endpoint_id:
            description: The owning endpoint's id.
            type: str
        endpoint_slug:
            description: The owning endpoint's slug.
            type: str
        endpoint_state:
            description: C(active) or C(revoked).
            type: str
        agent_name:
            description: The agent name of the owning endpoint.
            type: str
        source_type:
            description: The webhook's source type, for example C(github) or C(generic).
            type: str
        target_queue:
            description: The queue it routes to by default.
            type: str
        trust_mode:
            description: C(signed) or C(token).
            type: str
        rule_count:
            description: How many routing rules it carries.
            type: int
webhook:
    description: The webhook named by O(webhook_id).
    returned: when O(webhook_id) is set and found
    type: dict
rules:
    description: The webhook's routing configuration, the shape M(tvdinner.switchboard.webhook_rules) declares.
    returned: when O(webhook_id) is set and found
    type: dict
    contains:
        rules:
            description: The ordered routing rules. The first match decides.
            type: list
            elements: dict
        default_action:
            description: Where a delivery that matches no rule goes.
            type: dict
        params:
            description: Values bound as C($params) in every rule.
            type: dict
        grant:
            description: The queues and endpoints the rules may name.
            type: dict
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    get_client_from_module,
    switchboard_argument_spec,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError


def run_module():
    argument_spec = switchboard_argument_spec()
    argument_spec.update(
        webhook_id=dict(type='str'),
        endpoint_ref=dict(type='str'),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        webhooks = client.list_webhooks()

        endpoint_ref = module.params.get('endpoint_ref')
        if endpoint_ref:
            endpoint = client.find_endpoint(endpoint_ref)
            if endpoint is None:
                module.fail_json(msg="Endpoint '{0}' not found".format(endpoint_ref), **result)
            webhooks = [w for w in webhooks if w.get('endpoint_id') == endpoint['id']]
        result['webhooks'] = webhooks

        webhook_id = module.params.get('webhook_id')
        if webhook_id:
            webhook = client.get_webhook(webhook_id)
            if webhook is None:
                module.fail_json(msg="Webhook '{0}' not found".format(webhook_id), **result)
            result['webhook'] = webhook
            result['rules'] = client.get_webhook_rules(webhook_id)

        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
