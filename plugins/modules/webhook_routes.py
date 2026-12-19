#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: webhook_routes
short_description: Declare which endpoints a Switchboard webhook delivers to
description:
    - Keeps the set of endpoints a webhook is routed to, besides its owner, exactly as declared.
    - A routed endpoint is in the webhook's grant, so a routing rule may name it.
    - With I(purge=true), the default, a route that is declared is added and one that is not is
      removed. With I(purge=false), routes are only added.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    webhook_id:
        description: The webhook whose routes are declared.
        type: str
        required: true
    routes:
        description:
            - The endpoints the webhook also delivers to, each a slug or an id.
            - Must be active endpoints the operator owns.
        type: list
        elements: str
        required: true
    purge:
        description: Remove routes that O(routes) does not name.
        type: bool
        default: true
'''

EXAMPLES = r'''
- name: Deliver the forge webhook to three reviewers
  tvdinner.switchboard.webhook_routes:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    webhook_id: "{{ forge.webhooks[0].webhook_id }}"
    routes:
      - kagent-review-qwen
      - kagent-review-prism-flash
      - kagent-review-glm
'''

RETURN = r'''
routes:
    description: The endpoints the webhook delivers to after the run, newest grant first.
    returned: always
    type: list
    elements: dict
    contains:
        target_endpoint_id:
            description: The routed endpoint's id.
            type: str
        granted_at:
            description: When the route was granted.
            type: str
added:
    description: The endpoint ids this run routed to.
    returned: always
    type: list
    elements: str
removed:
    description: The endpoint ids this run stopped routing to.
    returned: always
    type: list
    elements: str
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    get_client_from_module,
    switchboard_argument_spec,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError


def resolve(client, refs):
    """Turn slugs and ids into endpoint ids, refusing anything unknown or not active."""
    ids = []
    for ref in refs:
        endpoint = client.find_endpoint(ref)
        if endpoint is None:
            raise ValueError("Endpoint '{0}' not found".format(ref))
        if endpoint.get('state') != 'active':
            raise ValueError("Endpoint '{0}' is {1}".format(ref, endpoint.get('state')))
        if endpoint['id'] not in ids:
            ids.append(endpoint['id'])
    return ids


def run_module():
    argument_spec = switchboard_argument_spec()
    argument_spec.update(
        webhook_id=dict(type='str', required=True),
        routes=dict(type='list', elements='str', required=True),
        purge=dict(type='bool', default=True),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False, added=[], removed=[])

    try:
        client = get_client_from_module(module)
        webhook_id = module.params['webhook_id']
        if client.get_webhook(webhook_id) is None:
            module.fail_json(msg="Webhook '{0}' not found".format(webhook_id), **result)

        try:
            wanted = resolve(client, module.params['routes'])
        except ValueError as e:
            module.fail_json(msg=str(e), **result)

        current = client.list_webhook_routes(webhook_id)
        have = [route.get('target_endpoint_id') for route in current]
        to_add = [endpoint_id for endpoint_id in wanted if endpoint_id not in have]
        to_remove = [] if not module.params['purge'] else [
            endpoint_id for endpoint_id in have if endpoint_id not in wanted]

        result['added'] = to_add
        result['removed'] = to_remove
        result['changed'] = bool(to_add or to_remove)
        if not result['changed'] or module.check_mode:
            result['routes'] = current
            module.exit_json(**result)

        for endpoint_id in to_remove:
            client.remove_webhook_route(webhook_id, endpoint_id)
        for endpoint_id in to_add:
            client.add_webhook_route(webhook_id, endpoint_id)
        result['routes'] = client.list_webhook_routes(webhook_id)
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
