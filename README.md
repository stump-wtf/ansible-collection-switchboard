# tvdinner.switchboard

Ansible modules for [Switchboard](https://github.com/stump-wtf/switchboard), the webhook-to-todo
queue for agents. Vend an agent's MCP endpoint, declare a webhook's routing rules and delivery
routes, push a todo by hand, and pause or resume a queue, all idempotently and in check mode.

HTTP handling comes from `tvdinner.core`'s shared REST client.

## Modules

| Module | What it manages |
|---|---|
| `endpoint` | Vend, adjust or revoke an agent endpoint. The credential is returned once, when minted. |
| `endpoint_info` | List endpoints, or read one by slug or id. |
| `webhook_info` | List the webhooks your endpoints own, with the rules of one. |
| `webhook_rules` | A webhook's whole routing configuration: ordered jq rules, default action, params. |
| `webhook_routes` | The endpoints a webhook also delivers to, as an exact set. |
| `webhook_rules_test` | Dry-run rules against a sample payload or a stored event. Saves nothing. |
| `todo_push` | Hand an endpoint you own a todo and ring its doorbell. |
| `queue` | Pause or resume delivery on a queue. |

## Install

`tvdinner.core` is a dependency and neither collection is on Galaxy yet, so install both from
git in a `requirements.yml`:

```yaml
collections:
  - name: https://github.com/tvdinner/ansible-collection-core.git
    type: git
    version: main
  - name: https://github.com/stump-wtf/ansible-collection-switchboard.git
    type: git
    version: main
```

```sh
ansible-galaxy collection install -r requirements.yml
```

## Authentication

The operator API has no static token. Every call needs an operator OAuth access token, the one
the `switchboard` CLI signs in with. Sign in once with `switchboard login https://switchboard.example.com`.
The token expires after a few hours and the CLI refreshes it, so a playbook run reads the CLI's
credentials file rather than caching the value. `switchboard_credentials_file` is where the CLI
keeps them, for example `~/Library/Application Support/switchboard/credentials.json` on macOS.

## Vend an endpoint

```yaml
- name: Read the credentials the switchboard CLI holds
  ansible.builtin.set_fact:
    switchboard_credentials: "{{ lookup('ansible.builtin.file', switchboard_credentials_file) | from_json }}"

- name: Vend an endpoint for a review agent
  tvdinner.switchboard.endpoint:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_credentials.access_token }}"
    name: review-qwen
    queue: review-small
    verbs: [todo]
  register: vended

- name: Store the credential where only its consumer reads it
  community.hashi_vault.vault_kv2_write:
    path: agents/review-qwen
    data:
      token: "{{ vended.token }}"
      mcp_url: "{{ vended.mcp_url }}"
```

`endpoint` returns `token` only on the run that minted it. Later runs find the endpoint and never
see the credential, so a lost token is fixed by revoking and vending again.

## Routing by tag

Rules are jq over the routing envelope, first match wins. This sends pull requests to a reviewer
by their size label:

```yaml
- name: Route pull requests by size label
  tvdinner.switchboard.webhook_rules:
    api_url: https://switchboard.example.com
    access_token: "{{ switchboard_credentials.access_token }}"
    webhook_id: "{{ forge_webhook.webhook_id }}"
    rules:
      - id: review-small
        name: size/S and size/M pull requests go to the Qwen reviewer
        expr: >-
          ([.payload.pull_request.labels[]?.name | ascii_downcase] | any(. == "size/s" or . == "size/m"))
          and .kind == "pull_request" and .payload.action == "review_requested"
        action:
          queue: review-small
          endpoints: ["{{ vended.endpoint.id }}"]
      - id: everything-else
        expr: "true"
        action: {drop: true}
```

`endpoints` in an action are endpoint ids. `webhook_routes` adds those endpoints as delivery
targets first; a rule may only name an endpoint the webhook already routes to.

## Development

```sh
git clone https://github.com/tvdinner/ansible-collection-core.git ../tvdinner-core
make check   # lint + test
```

## License

MIT
