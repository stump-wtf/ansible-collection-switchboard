#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: endpoint_info
short_description: List Switchboard endpoints, or read one
description:
    - List the vended endpoints the signed-in operator owns.
    - With O(ref), read one endpoint by its slug or id. Credentials are never returned.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    ref:
        description: The endpoint's slug or id. Absent lists every endpoint.
        type: str
'''

EXAMPLES = r'''
- name: List the operator's endpoints
  tvdinner.switchboard.endpoint_info:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
  register: endpoints

- name: Read one endpoint
  tvdinner.switchboard.endpoint_info:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    ref: review-qwen
  register: endpoint
'''

RETURN = r'''
endpoints:
    description: Every endpoint the operator owns.
    returned: when O(ref) is absent
    type: list
    elements: dict
    contains:
        id:
            description: The endpoint's id.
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
endpoint:
    description: The one endpoint named by O(ref).
    returned: when O(ref) is set and found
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
        ref=dict(type='str'),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        ref = module.params.get('ref')

        if ref:
            endpoint = client.find_endpoint(ref)
            if endpoint is None:
                module.fail_json(msg="Endpoint '{0}' not found".format(ref), **result)
            result['endpoint'] = endpoint
        else:
            result['endpoints'] = client.list_endpoints()

        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
