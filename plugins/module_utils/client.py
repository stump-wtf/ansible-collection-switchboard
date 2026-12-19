# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Joe Stump <joe@joestump.net>
# MIT License (see LICENSE)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.tvdinner.switchboard.plugins.module_utils.rest import (
    AUTH_BEARER,
    RESTClient,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.rest import (
    TVDinnerError as SwitchboardError,
)
from ansible_collections.tvdinner.switchboard.plugins.module_utils.rest import (
    TVDinnerNotFoundError as SwitchboardNotFoundError,
)

__all__ = [
    'AUTH_BEARER',
    'RESTClient',
    'SwitchboardError',
    'SwitchboardNotFoundError',
]


class SwitchboardClient(RESTClient):
    """Switchboard operator API client built on the REST client tvdinner.core ships.

    Auth, JSON handling, timeouts, TLS verification and error mapping are
    inherited; this class only carries the operator API's routes. Every route
    needs an operator OAuth bearer, which RESTClient sends as AUTH_BEARER.
    """

    API_PREFIX = '/api/v1'

    def __init__(self, url, token, **kwargs):
        super(SwitchboardClient, self).__init__(url, token, **kwargs)
        self.base_url = self.base_url + self.API_PREFIX

    def _error_message(self, parsed, body, error):
        """Switchboard answers with C(error) on the API and C(detail) on problem responses."""
        if isinstance(parsed, dict):
            message = parsed.get('error') or parsed.get('detail')
            if message:
                return message
        return super(SwitchboardClient, self)._error_message(parsed, body, error)

    def list_agents(self):
        return self.request('GET', '/agents') or []

    def list_endpoints(self):
        return self.request('GET', '/endpoints') or []

    def find_endpoint(self, ref):
        """Return the operator's endpoint whose slug or id is C(ref), else None."""
        for endpoint in self.list_endpoints():
            if endpoint.get('slug') == ref or endpoint.get('id') == ref:
                return endpoint
        return None

    def vend_endpoint(self, payload):
        return self.request('POST', '/endpoints', data=payload)

    def edit_endpoint(self, ref, default_lease_ttl_seconds):
        return self.request(
            'PATCH',
            '/endpoints/{0}'.format(ref),
            data={'default_lease_ttl_seconds': default_lease_ttl_seconds},
        )

    def revoke_endpoint(self, ref):
        return self.request('POST', '/endpoints/{0}/revoke'.format(ref))

    def widen_endpoint_scope(self, ref, payload):
        return self.request('POST', '/endpoints/{0}/scope/widen'.format(ref), data=payload)

    def list_webhooks(self):
        response = self.request('GET', '/webhooks') or {}
        return response.get('webhooks', [])

    def get_webhook(self, webhook_id):
        """Return the webhook summary, or None when it is outside the operator's reach."""
        for webhook in self.list_webhooks():
            if webhook.get('webhook_id') == webhook_id:
                return webhook
        return None

    def get_webhook_rules(self, webhook_id):
        return self.request('GET', '/webhooks/{0}/rules'.format(webhook_id))

    def set_webhook_rules(self, webhook_id, payload):
        return self.request('PUT', '/webhooks/{0}/rules'.format(webhook_id), data=payload)

    def test_webhook_rules(self, webhook_id, payload):
        return self.request('POST', '/webhooks/{0}/rules/test'.format(webhook_id), data=payload)

    def list_webhook_routes(self, webhook_id):
        response = self.request('GET', '/webhooks/{0}/routes'.format(webhook_id)) or {}
        return response.get('routes', [])

    def add_webhook_route(self, webhook_id, endpoint_id):
        return self.request(
            'PUT', '/webhooks/{0}/routes/{1}'.format(webhook_id, endpoint_id))

    def remove_webhook_route(self, webhook_id, endpoint_id):
        return self.request(
            'DELETE', '/webhooks/{0}/routes/{1}'.format(webhook_id, endpoint_id))

    def set_webhook_provider_connection(self, webhook_id, payload):
        return self.request(
            'PUT', '/webhooks/{0}/provider-connection'.format(webhook_id), data=payload)

    def push_todo(self, ref, payload):
        return self.request('POST', '/endpoints/{0}/todos'.format(ref), data=payload)

    def list_queues(self):
        response = self.request('GET', '/queues')
        if isinstance(response, list):
            return response
        return (response or {}).get('queues', [])

    def find_queue(self, name):
        for queue in self.list_queues():
            if queue.get('name') == name or queue.get('queue') == name:
                return queue
        return None

    def set_queue_paused(self, name, paused, reason=None):
        verb = 'pause' if paused else 'resume'
        data = {'reason': reason} if paused and reason else None
        return self.request('POST', '/queues/{0}/{1}'.format(name, verb), data=data)
