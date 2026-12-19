#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: endpoint
short_description: Vend, adjust or revoke a Switchboard agent endpoint
description:
    - Vends an agent's MCP endpoint in one call, which also registers the agent, creates its queue
      and mints a token-trust ingestion webhook.
    - The bearer credential is shown once, on the run that mints the endpoint, and is returned as
      O(token). A later run finds the endpoint by O(name) and never sees the credential again.
    - On an existing endpoint the module adds what is missing. A queue or a verb not yet granted is
      widened in; scope can only grow. O(default_lease_ttl_seconds) is edited when it differs.
    - With I(state=absent) the endpoint is revoked, and its credential stops working at once.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    name:
        description: The agent name. The endpoint slug derives from it.
        type: str
        required: true
    state:
        description: Whether the endpoint should exist and be active.
        type: str
        choices: [present, absent]
        default: present
    queue:
        description:
            - The single queue the endpoint drains and its webhook routes to.
            - Required when vending. Ignored for an endpoint that already drains other queues,
              unless it is missing, and then it is added.
        type: str
    verbs:
        description:
            - The MCP verbs to grant.
            - Verb names or the presets C(todo), C(webhook-admin) and C(all). Absent vends the
              default grant, the todo verbs and the endpoint's own lease verbs.
            - On an existing endpoint a verb not yet granted is widened in. A preset counts as
              granted: the server stores the verbs it expands to.
        type: list
        elements: str
    replay_targets:
        description:
            - Replay destinations the endpoint owns. Each must be https on a public address.
            - Only used when vending.
        type: list
        elements: str
    default_lease_ttl_seconds:
        description:
            - The lease a claim or heartbeat gets when the call passes none. 60 to 86400.
            - Absent leaves the endpoint's setting alone, and vends with the server default.
        type: int
'''

EXAMPLES = r'''
- name: Vend an endpoint for a review agent
  tvdinner.switchboard.endpoint:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    name: review-qwen
    queue: review-small
    verbs: [todo]
  register: vended

- name: Give an endpoint a longer default lease
  tvdinner.switchboard.endpoint:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    name: review-qwen
    default_lease_ttl_seconds: 3600

- name: Revoke an endpoint
  tvdinner.switchboard.endpoint:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    name: review-qwen
    state: absent
'''

RETURN = r'''
endpoint:
    description: The endpoint as the operator API lists it, without credentials.
    returned: always, except in check mode when it would be minted
    type: dict
    contains:
        id:
            description: The endpoint's id, which routing rules name.
            type: str
        slug:
            description: The endpoint's slug.
            type: str
        agent_name:
            description: The agent name it was vended under.
            type: str
        state:
            description: C(active) or C(revoked).
            type: str
        queues:
            description: The queues it drains.
            type: list
            elements: str
        verbs:
            description: The MCP verbs it may call.
            type: list
            elements: str
        default_lease_ttl_seconds:
            description: Its default lease in seconds, or null for the server default.
            type: int
token:
    description:
        - The endpoint's bearer credential.
        - Returned ONCE, by the run that minted the endpoint. Store it then; it cannot be read again.
    returned: when the endpoint is minted
    type: str
mcp_url:
    description: The endpoint's MCP URL.
    returned: when the endpoint is minted
    type: str
webhook:
    description: The ingestion webhook minted with the endpoint.
    returned: when the endpoint is minted
    type: dict
    contains:
        webhook_id:
            description: The webhook's id, which the routing modules take.
            type: str
        ingest_url:
            description:
              - The ingest URL. It is the webhook's credential, shown once.
              - Point the producer's webhook at it.
            type: str
        trust_mode:
            description: Always C(token).
            type: str
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.tvdinner.switchboard.plugins.module_utils.common import (
    get_client_from_module,
    switchboard_argument_spec,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.client import SwitchboardError


VERB_PRESETS = ('todo', 'webhook-admin', 'all')


def find_by_name(client, name):
    found = None
    for endpoint in client.list_endpoints():
        if endpoint.get('agent_name') == name:
            if endpoint.get('state') == 'active':
                return endpoint
            found = endpoint
    return found


def vend_payload(module):
    payload = {'name': module.params['name']}
    if module.params['queue'] is not None:
        payload['queue'] = module.params['queue']
    if module.params['verbs'] is not None:
        payload['verbs'] = module.params['verbs']
    if module.params['replay_targets'] is not None:
        payload['replay_targets'] = module.params['replay_targets']
    if module.params['default_lease_ttl_seconds'] is not None:
        payload['default_lease_ttl_seconds'] = module.params['default_lease_ttl_seconds']
    return payload


def reconcile(module, client, endpoint):
    result = dict(changed=False, endpoint=dict(endpoint))
    wanted_ttl = module.params['default_lease_ttl_seconds']
    current_ttl = endpoint.get('default_lease_ttl_seconds')
    if wanted_ttl is not None and current_ttl != wanted_ttl:
        result['changed'] = True
        if not module.check_mode:
            result['endpoint'] = client.edit_endpoint(endpoint['slug'], wanted_ttl)

    additions = {}
    queue = module.params['queue']
    if queue is not None and queue not in (endpoint.get('queues') or []):
        additions['add_webhook_queues'] = [queue]
    verbs = module.params['verbs']
    if verbs:
        # A preset is expanded server-side into the verbs the endpoint lists,
        # so its name is never among them and is taken as already granted.
        missing = [verb for verb in verbs
                   if verb not in VERB_PRESETS and verb not in (endpoint.get('verbs') or [])]
        if missing:
            additions['add_scope_verbs'] = missing
    if additions:
        result['changed'] = True
        if not module.check_mode:
            payload = dict(additions, confirm=True)
            client.widen_endpoint_scope(endpoint['slug'], payload)
            result['endpoint'] = client.find_endpoint(endpoint['id']) or result['endpoint']
    return result


def run_module():
    argument_spec = switchboard_argument_spec()
    argument_spec.update(
        name=dict(type='str', required=True),
        state=dict(type='str', choices=['present', 'absent'], default='present'),
        queue=dict(type='str'),
        verbs=dict(type='list', elements='str'),
        replay_targets=dict(type='list', elements='str'),
        default_lease_ttl_seconds=dict(type='int'),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        endpoint = find_by_name(client, module.params['name'])

        if module.params['state'] == 'absent':
            if endpoint is not None and endpoint.get('state') == 'active':
                result['changed'] = True
                if not module.check_mode:
                    client.revoke_endpoint(endpoint['slug'])
                    endpoint = client.find_endpoint(endpoint['id'])
            if endpoint is not None:
                result['endpoint'] = dict(endpoint)
            module.exit_json(**result)

        if endpoint is None:
            result['changed'] = True
            if module.check_mode:
                module.exit_json(**result)
            vended = client.vend_endpoint(vend_payload(module))
            result['token'] = vended.get('token')
            result['mcp_url'] = vended.get('mcp_url')
            result['webhook'] = vended.get('webhook')
            result['endpoint'] = client.find_endpoint(vended.get('slug')) or {
                key: vended[key] for key in ('slug', 'agent_name', 'queue', 'verbs')
                if key in vended
            }
            module.exit_json(**result)

        if endpoint.get('state') != 'active':
            module.fail_json(
                msg="Endpoint {0} is {1}. A revoked endpoint cannot be reused; revoke nothing and "
                    "choose another name.".format(endpoint.get('slug'), endpoint.get('state')),
                **result
            )

        result.update(reconcile(module, client, endpoint))
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
