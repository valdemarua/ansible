# Repository instructions

Read `README.md` for the role catalog and operating procedures. Architecture,
commands and role conventions are documented below. Use FQCN modules and role-prefixed
variables. Reuse the existing playbooks and external-inventory workflow.

## Keep changes and tests proportional

- `dev_services` is a small Compose deployment: static service definitions
  and `community.docker.docker_compose_v2`.
  Avoid custom lifecycle managers, elaborate test harnesses or general-purpose
  service generation.
- Run `make check` for Ansible/Compose changes: lint plus a daemon-free
  configuration test that the Compose file parses without private inputs and
  publishes only loopback core endpoints. This needs the Compose CLI, not a
  running Docker daemon. Documentation-only changes need no infrastructure test run.
- Run `make test` when changing `packages`, `fail2ban` or `logrotate` and Docker
  is available. One root `molecule/default` scenario applies these roles together,
  checks idempotency, and verifies an extra package, the active SSH jail and valid
  logrotate configuration with a nondefault override. It does not test all of
  `base.yml`, other roles or `dev_services`; do not claim broader coverage.
- Use the README's short manual smoke test on an explicitly selected disposable
  host when runtime verification is warranted. Do not create VMs, start Docker,
  reboot machines or install extra test infrastructure for routine checks unless
  the user requests it. Report unavailable checks and their reason accurately.
- SSH access, firewall, Docker networking and boot behavior need a deliberate
  Ubuntu-host check before deployment when those behaviors change. A privileged
  Molecule container does not establish those host-level guarantees.
- Add tests for material behavior or regression risk; avoid tests that merely
  duplicate task definitions. Never claim persistence, native connectivity or
  idempotency was verified from lint/configuration parsing alone.

## Scope and safety

- Apply `dev_services` only through the `devboxes` play after `docker`. Preserve
  Dokploy, k3s and base provisioning behavior.
- Default shared services are PostgreSQL 18 and Redis. Keep MySQL/MariaDB
  deferred until requested; project-specific OpenSearch, Memcached and Selenium
  normally remain in application Compose files. README gives extension paths.
- Keep credentials in private inventory, never in Git. Suppress secret task
  output/diffs; retain explicit loopback ports, named volumes and controlled
  image updates. Do not remove data volumes or prune Docker automatically.
- Keep README's role catalog, operating guide and relevant architecture notes
  accurate when adding or changing a role.
- Implementation does not authorize live deployment or application data
  migration. Use explicit test inventories for checks and obtain separate
  direction before deploying to a live host.

## Git workflow

- Commit and push finished work directly to `master` once its checks pass; do
  not create feature branches or pull requests unless asked. Keep the history
  linear.

## Commands

**Install all dependencies (Python deps + Ansible Galaxy collections):**
```bash
make setup
```
Requires `uv` (`brew install uv`). uv handles Python automatically.

**Run a playbook:**
```bash
# First run on a fresh server (as provider's default user)
ansible-playbook base.yml --limit your-server.com -e ansible_user=root

# All subsequent runs (as the configured administrator from inventory)
ansible-playbook base.yml --limit your-server.com
ansible-playbook devbox.yml --limit your-devbox.com
ansible-playbook dokploy_server.yml --limit your-server.com
ansible-playbook hermes_server.yml --limit your-server.com
ansible-playbook k3s_server.yml --limit your-server.com
```

**Dry-run:**
```bash
ansible-playbook base.yml --check
```

**Routine checks (no running Docker daemon required):**
```bash
make check  # ansible-lint + shared-service configuration tests
make lint   # lint alone
```

**Base role integration (Docker required):** `make test` runs the root
`molecule/default` scenario for packages, fail2ban and logrotate together.

**Integration tests (against a local Lima VM):**
```bash
bin/vm-setup                           # create + start VM, writes hosts.local
ansible-playbook base.yml -i hosts.local --limit test
```

## Inventory

Copy `hosts.sample` to `hosts`, or run
`make link-inventory INVENTORY=/absolute/path/to/inventory` to link an external
inventory directory, including its `group_vars`. `hosts` is gitignored.
Keep authorized public keys in the inventory's `admin_user_ssh_keys` list;
the administrator role rejects an empty list. See the README's inventory example
for the expected hosts, connection settings, and key data. Inventory groups:
- `[dokploy_servers]` — `dokploy_server.yml`
- `[devboxes]` — `devbox.yml`; defaults to the `dev` administrator, overridable per host
- `[k3s_servers]` — `k3s_server.yml`
- `[hermes_servers]` — `hermes_server.yml`
- `[test]` — local Lima VM, populated by `bin/vm-setup` into `hosts.local`

`ansible.cfg` sets `inventory = ./hosts` with `host_key_checking = False` always on.

## Architecture

**Playbook layering** via `import_playbook`:
- `base.yml` — foundation (packages, admin_user, ssh_hardening, sysctl, ufw, fail2ban, logrotate). Targets `all`. First run: pass `-e ansible_user=ubuntu` (or whatever the provider's default user is) to create the configured administrator. All subsequent runs: use that administrator from inventory. The account defaults to `deploy` for backward compatibility.
- `devbox.yml` — imports base, then applies `docker`, `dev_services`, `rex` and `google_chrome` for `devboxes`. The profile defaults to a `dev` account with zsh and adds Stow, libvips, `libpq-dev` (for source builds of the `pg` gem) and `postgresql-client`; use `admin_user_name` to choose a personal account instead. Its UFW profile exposes SSH only, and `docker_default_bind_ip: 127.0.0.1` keeps Docker-published ports (which bypass UFW) on localhost. `dev_services` deploys shared PostgreSQL 18 and Redis from a static Compose file to `/opt/dev-services`, explicitly binding both ports to loopback. PostgreSQL uses `trust` authentication (no passwords, like a local Homebrew install), so its port must stay loopback-only; the role also creates a superuser named after the administrator, so applications configure only `host: 127.0.0.1` and their database names. `rex` installs the Rex package from its APT repository with a pin that blocks Ubuntu's unrelated Perl `rex`, and enables lingering; each account enables its own server with `rex server install` on the host. `google_chrome` installs `google-chrome-stable` for headless system specs (Cuprite or Selenium); it only bootstraps Google's key and APT source, which the package maintains afterwards. Runtime/CLI setup remains in dotfiles.
- `dokploy_server.yml` — imports `base.yml`, then installs Docker and Dokploy for `dokploy_servers`. Dokploy owns its application stack and Traefik instance.
- `hermes_server.yml` — imports `base.yml`, then installs Docker for `hermes_servers`, with the SSH-only firewall and `docker_default_bind_ip: 127.0.0.1`. Hermes Agent runs from its official image, started by hand; its credentials stay on the server, and Ansible does not manage it.
- `k3s_server.yml` — imports `base.yml`, then applies k3s + helm + cert_manager + argocd to `k3s_servers`.

**Variables** live in `group_vars/`:
- `group_vars/all.yml` — `ufw_ssh_port`, `timezone`
- `group_vars/devboxes.yml` — development administrator defaults and additional packages
- `group_vars/dokploy_servers.yml` — public web ports
- `group_vars/hermes_servers.yml` — loopback Docker bind address; extra packages for Hermes go here
- `group_vars/k3s_servers.yml` — `cert_manager_email`, `cert_manager_staging`, `argocd_chart_version`, public web ports

**TLS strategy by playbook:**
- `dokploy_server.yml` — Dokploy manages its own Traefik proxy and certificates.
- `k3s_server.yml` — cert-manager + ClusterIssuer. `cert_manager_staging: true` by default; set `false` for production.

**k3s role** copies `/etc/rancher/k3s/k3s.yaml` to `~/.kube/config` for `ansible_user`. The cert_manager and argocd roles run as root (`become: true`) and use `KUBECONFIG: /etc/rancher/k3s/k3s.yaml` directly.

## Testing

CI runs `make check` and one `make test` job via `.github/workflows/ci.yml`.
The root Molecule scenario tests packages, fail2ban and logrotate together,
including idempotency and configuration validation. It does not exercise the
full base playbook or host-level SSH/firewall/networking behavior. Deliberate
Ubuntu host checks can use the optional Lima workflow; do not create a VM for
routine changes.

Shared services: `uv run python -m unittest discover -s tests/dev_services -v`
checks the Compose configuration without a daemon.
See README for a short manual smoke test on a disposable Ubuntu host. Keep this
role small: it deploys a static Compose file and invokes the
Compose module. The Molecule scenario does not cover `docker` or
`dev_services`. Follow the testing scope and deployment boundaries above.

Keep optional MySQL/MariaDB support deferred. Add a future shared service to
`roles/dev_services/files/compose.yaml` with its own profile and keep it out of
the default deployment task's `services` list. Optional credentials must not
break Compose parsing when absent. Project-specific OpenSearch, Memcached and
Selenium normally belong in application Compose files. See README for the full
role catalog, extension locations, credentials, test isolation and operations.

**colima users:** set `DOCKER_HOST` in `~/.zshrc` if needed for other tooling:
```bash
export DOCKER_HOST="unix://${HOME}/.colima/default/docker.sock"
```

## Role Conventions

All roles target Ubuntu/Debian (apt). Structure: `tasks/main.yml`, optionally `defaults/main.yml`, `templates/`, `handlers/main.yml`. Use `template:` with a bare filename — Ansible resolves from the role's `templates/` directory automatically. Do not use absolute paths in `src:`.

All module calls use FQCN (`ansible.builtin.*`, `community.general.*`, `community.docker.*`). Handler names use title case (`Restart fail2ban`) — `notify:` references must match exactly. Role variable names must be prefixed with the role name (e.g. `ufw_ssh_port`, not `ssh_port`).
