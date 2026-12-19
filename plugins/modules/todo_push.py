#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: todo_push
short_description: Hand a Switchboard endpoint a todo and ring its doorbell
description:
    - Mints one todo on an endpoint the operator owns and rings its doorbell as a verified
      delivery does. History records which human asked.
    - With O(key) the push is idempotent. The same key again returns the todo that is already live.
    - The title and payload reach the agent as untrusted content.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    endpoint:
        description: The endpoint to hand the todo to, by slug or id.
        type: str
        required: true
    title:
        description: The doorbell's one line, 200 characters at most. Detail belongs in O(payload).
        type: str
        required: true
    queue:
        description:
            - One of the endpoint's queues.
            - Absent uses the only queue, which an endpoint vended with one queue has.
        type: str
    kind:
        description: What the todo reports as its kind.
        type: str
        default: operator
    payload:
        description: Any JSON, handed to the agent verbatim.
        type: json
    key:
        description: Idempotency key, scoped to the endpoint.
        type: str
'''

EXAMPLES = r'''
- name: Ask a reviewer to look at a pull request
  tvdinner.switchboard.todo_push:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    endpoint: review-qwen
    title: "Review owner/repo#42"
    key: review-owner-repo-42
    payload:
      repo: owner/repo
      pr: 42
  register: pushed
'''

RETURN = r'''
todo:
    description: The todo that was pushed.
    returned: always, except in check mode
    type: dict
    contains:
        id:
            description: The todo's id.
            type: int
        queue:
            description: The queue it landed in.
            type: str
        state:
            description: The todo's state.
            type: str
        created:
            description: False when an idempotency key returned a todo that already existed.
            type: bool
        event_id:
            description: The delivery event the push was recorded as.
            type: int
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
        endpoint=dict(type='str', required=True),
        title=dict(type='str', required=True),
        queue=dict(type='str'),
        kind=dict(type='str', default='operator'),
        payload=dict(type='json'),
        key=dict(type='str'),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=True)

    try:
        client = get_client_from_module(module)
        ref = module.params['endpoint']
        endpoint = client.find_endpoint(ref)
        if endpoint is None:
            module.fail_json(msg="Endpoint '{0}' not found".format(ref), **result)
        if endpoint.get('state') != 'active':
            module.fail_json(msg="Endpoint '{0}' is {1}".format(ref, endpoint.get('state')), **result)

        if module.check_mode:
            module.exit_json(**result)

        body = {'title': module.params['title']}
        if module.params['kind'] != 'operator':
            body['kind'] = module.params['kind']
        if module.params['queue'] is not None:
            body['queue'] = module.params['queue']
        if module.params['payload'] is not None:
            body['payload'] = json_value(module.params['payload'])
        if module.params['key'] is not None:
            body['key'] = module.params['key']
        outcome = client.push_todo(endpoint['slug'], body)
        result['changed'] = bool(outcome.get('created', True))
        result['todo'] = outcome
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
