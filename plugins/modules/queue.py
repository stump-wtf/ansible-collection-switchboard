#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: queue
short_description: Pause or resume delivery on a Switchboard queue
description:
    - A paused queue keeps taking webhooks and delivers nothing, until it is resumed.
    - Resuming rings the queue's backlog. Pausing a paused queue only refreshes the reason.
version_added: "1.0.0"
author:
    - Joe Stump (@joestump)
extends_documentation_fragment:
    - tvdinner.switchboard.switchboard
options:
    name:
        description: The queue's name.
        type: str
        required: true
    paused:
        description: Whether delivery on the queue should be paused.
        type: bool
        required: true
    reason:
        description: Why it is paused. Shown on the board and kept in the audit trail.
        type: str
'''

EXAMPLES = r'''
- name: Hold reviews while the reviewers are rebuilt
  tvdinner.switchboard.queue:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    name: review-small
    paused: true
    reason: reviewers are being rebuilt

- name: Let the backlog through
  tvdinner.switchboard.queue:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_token }}"
    name: review-small
    paused: false
'''

RETURN = r'''
queue:
    description: The queue after the run.
    returned: always
    type: dict
    contains:
        queue:
            description: The queue's name.
            type: str
        pending:
            description: Todos waiting on it.
            type: int
        claimed:
            description: Todos claimed from it.
            type: int
        paused:
            description: Whether delivery is paused.
            type: bool
        reason:
            description: Why it is paused.
            type: str
        paused_at:
            description: When it was paused.
            type: str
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
        name=dict(type='str', required=True),
        paused=dict(type='bool', required=True),
        reason=dict(type='str'),
    )

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )

    result = dict(changed=False)

    try:
        client = get_client_from_module(module)
        name = module.params['name']
        paused = module.params['paused']
        queue = client.find_queue(name)

        if queue is None:
            if not paused:
                module.exit_json(queue={'queue': name, 'pending': 0, 'claimed': 0, 'paused': False}, **result)
            result['changed'] = True
            if module.check_mode:
                module.exit_json(**result)
        elif queue.get('paused') != paused:
            result['changed'] = True
        elif paused and module.params['reason'] and queue.get('reason') != module.params['reason']:
            result['changed'] = True

        if result['changed'] and not module.check_mode:
            client.set_queue_paused(name, paused, module.params['reason'])
            queue = client.find_queue(name)

        if queue is not None:
            result['queue'] = queue
        module.exit_json(**result)

    except SwitchboardError as e:
        module.fail_json(msg=str(e), **result)


def main():
    run_module()


if __name__ == '__main__':
    main()
