# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


class ModuleDocFragment:

    DOCUMENTATION = r'''
options:
    api_url:
        description:
            - Base URL of the Switchboard deployment.
            - For example, C(https://switchboard.example.com).
        type: str
        required: true
    access_token:
        description:
            - An operator OAuth access token. Switchboard has no static API token.
            - The O(switchboard) CLI obtains one with C(switchboard login) and keeps it in its
              credentials file; read C(access_token) out of that file.
            - It expires after a few hours, so read it on each run rather than storing it.
        type: str
        required: true
    validate_certs:
        description:
            - Whether to validate SSL certificates.
        type: bool
        default: true
    timeout:
        description:
            - Request timeout in seconds.
        type: int
        default: 30
notes:
    - This module requires the Switchboard operator API to be reachable.
    - Every call acts as the signed-in human who owns the access token, so it reaches only the
      endpoints and webhooks that human owns.
'''
