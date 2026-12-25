
## [0.18.5] - 2026-12-25

### CI

- use merl1 runners.

### Fixes

- have test relays forward DNS queries to the host's nameservers.


## [0.18.4] - 2026-12-22

### Fixes

- announce the local http iroh relay without editing chatmail.ini.


## [0.18.3] - 2026-12-21

### Fixes

- relay: make sure a proper iroh relay is set for a cmrelay/cmdeploy relays.

### Miscellaneous Tasks

- default to madmail 2.49.0 and cmrelay 0.7.0.
- use madmail v2.49.2 which fixes its own test suite against recent core.
- fix deltachat-rpc-client/server version for mini-test.


## [0.18.2] - 2026-12-14

### Features / Changes

- add @latest source form, resolving the newest release tag.

### Miscellaneous Tasks

- madmail: use 2.48.0-unstable as baseline for now.

## [0.18.1] - 2026-11-27

### Fixes

- skip link-local host nameservers when building the base image.


## [0.18.0] - 2026-11-23

### Features / Changes

- deploy relays from a cmrelay installer file.

### Fixes

- list containers that incus is still creating.

### Other

- avoid duplicating incus install.


## [0.17.5] - 2026-11-19

### Fixes

- give relay containers the launching host's nameservers.

### Miscellaneous Tasks

- don't install full incus package.


## [0.17.4] - 2026-11-18

### Fixes

- deploy madmail from its v2.42.0 release by default.


## [0.17.3] - 2026-11-18

### Fixes

- resolve through ns-localchat while cmdeploy runs on a relay.


## [0.17.2] - 2026-10-15

### CI

- run cmlxc's own madmail tests against madmail main.

### Fixes

- read IMAP credentials from `list_transports()`.

- fix `ssh_config_file` group ownership for non-admin incus.

- chmod is sufficient to secure SSH config permissions.

### Other

- default to madmail v2.29.1.


## [0.17.1] - 2026-09-17

### CI

- add nightly workflow.

### Features / Changes

- madmail: port deploy-madmail driver to v2 Rust build.

### Fixes

- don't trip on /etc/resolve.conf being a symlink.


## [0.17.0] - 2026-08-12

### CI

- stop pinning incus to 7.2, which no longer exists upstream.
- make incus image cache keys invalidate on real changes.
- run PR checks regardless of the base branch.

### Features / Changes

- some hardening and adapt to new workflows/chatmail policy.

### Fixes

- overwrite system-limits in cmlxc deploys.
- revert read-restriction that broke callers, but make sure git-credentials don't leak to them.
- max_load override name.

### Miscellaneous Tasks

- standardize on uv (chatmail/workflows tooling).

### Other

- Update .gitignore


## [0.16.0] - 2026-07-27

### Features / Changes

- use standard chatmail/workflows checks and release flows.

## [0.15.0] - 2026-06-29

### Features / Changes

- support cd src/relay_minitest && pytest --relay1 IPADDRESS.

### Fixes

- hardcode ssh_host chatmail.ini option to mail_domain.
- retain messages on imap folder via better method.
- fixate madmail to the last Go version  ([#23](https://github.com/chatmail/cmlxc/pull/23)).
- adapt to 7.2 configuration handling see https://discuss.linuxcontainers.org/t/incus-7-2-has-been-released/26879#p-91682-better-os-specific-handling-of-cli-configuration-7.

## [0.15.0] - 2026-06-29

### Features / Changes

- support cd src/relay_minitest && pytest --relay1 IPADDRESS.

### Fixes

- hardcode ssh_host chatmail.ini option to mail_domain.
- retain messages on imap folder via better method.
- fixate madmail to the last Go version  ([#23](https://github.com/chatmail/cmlxc/pull/23)).
- adapt to 7.2 configuration handling see https://discuss.linuxcontainers.org/t/incus-7-2-has-been-released/26879#p-91682-better-os-specific-handling-of-cli-configuration-7.

## [0.14.7] - 2026-05-11

### CI

- extend fullrun.py testing to cover cmdeploy ip relays.

### Miscellaneous Tasks

- release v0.14.7.

## [0.14.6] - 2026-05-11

### Fixes

- for lxc-test reuable work flow don't ever fall back to stale base images.

### Miscellaneous Tasks

- release v0.14.6.

## [0.14.5] - 2026-05-11

### Fixes

- make dnsutils available in all containers, as it's use for querying dns sanity in various places.

### Miscellaneous Tasks

- release v0.14.5.

## [0.14.4] - 2026-05-11

### Miscellaneous Tasks

- release v0.14.4.

### Other

- avoid initial unncessary initial resolveconf write in relays.
- remove 1GB unneecessary files before caching builder image.

## [0.14.3] - 2026-05-11

### Miscellaneous Tasks

- release v0.14.3.

### Other

- remove cmdeploy image caching. it constantly causes complications and doesn't provide that much gain..

## [0.14.2] - 2026-05-11

### Fixes

- cleanup and fix IP-relay handling.

### Miscellaneous Tasks

- release v0.14.2.

## [0.14.1] - 2026-05-10

### Fixes

- reintroduce uniform --ipv4-only option to deploy-* commands which affect container setup not deploy type (which might be DNS, IPV4, IPV6 for cmdeploy and "IPV4" (implicit) on madmail..

### Miscellaneous Tasks

- release v0.14.1.

## [0.14.0] - 2026-05-10

### Fixes

- [**breaking**] drop "--no-dns" deploy-cmdeploy and deploy-madmail "--ipv4-only" options, in favor of new "--type=DNS|IPV4|IPV6" deploy-cmdeploy option and defaulting deploy-madmail to ipv4 always..

### Miscellaneous Tasks

- release v0.14.0.

## [0.13.5] - 2026-05-07

### Fixes

- allow callers of reusable work flow to set cmlxc version, defaulting to main.

### Miscellaneous Tasks

- release v0.13.5.

## [0.13.4] - 2026-05-07

### Fixes

- prevent recursor from trying internal DNS resolution.

### Miscellaneous Tasks

- release v0.13.4.

## [0.13.3] - 2026-05-07

### Miscellaneous Tasks

- streamline release script.
- release v0.13.3.

## [0.13.2] - 2026-05-07

### Fixes

- fix cmlxc version display in workflows that call the reusable lxc-test workflow.

### Miscellaneous Tasks

- improve release script to provide full guidance until git push.
- release v0.13.2.

## [0.13.1] - 2026-05-07

### Features / Changes

- Add one-on-one http-only and smtp-only tests.

### Fixes

- Temporarily disable test_one_on_one_http_only ([#13](https://github.com/chatmail/cmlxc/pull/13)).
- flush recursor cache after zone load, and fix formatting.

### Miscellaneous Tasks

- re-enable mxdeliv test.
- release v0.13.1.

## [0.13.0] - 2026-04-29

### Features / Changes

- new "cmlxc deploy-cmdeploy --filtermail" option to transfer and use a custom filtermail binary.

### Miscellaneous Tasks

- release v0.13.0.

## [0.12.0] - 2026-04-29

### Features / Changes

- cmdeploy: add --no-dns option for deploying & testing IPv4-only relays ([#4](https://github.com/chatmail/cmlxc/pull/4)).
- introduce port-blocking and journalctl-reading for relay mini tests.

### Fixes

- cmdeploy: MX check can't work for no-dns.
- doin't break quoting or callers of lxc-test reusable workflow.
- fix formatting.

### Miscellaneous Tasks

- release v0.12.0.

## [0.11.0] - 2026-04-17

### Features / Changes

- add --ipv4-only option to init CLI, and refactor ipv6 handling.

### Miscellaneous Tasks

- release v0.11.0.

## [0.10.0] - 2026-04-17

### Features / Changes

- ci: run each cmlxc command as a separate step in GitHub UI.
- ci: split lxc-test into plan and run jobs for better UI visibility.

### Fixes

- resolve cross-relay DNS failures and improve CI command grouping.
- cli: support branches with slashes in --source and restore tests.

### Miscellaneous Tasks

- release v0.10.0.

### Other

- drop all previous cached images, to try to debug hanging cmdeploy/madmail tests.

## [0.9.0] - 2026-04-16

### Features / Changes

- "cmlxc status" can now take one or multiple hosts.

### Fixes

- support mixed cmdeploy/madmail testing.

### Miscellaneous Tasks

- release v0.9.0.

### Other

- wait for relay services to become ready.

### Refactor

- streamline wait/timeout from the various call sites.

## [0.8.1] - 2026-04-15

### Miscellaneous Tasks

- release v0.8.1.

### Other

- minimize cached builder images.

## [0.8.0] - 2026-04-15

### Features / Changes

- madmail: add mandatory install flags for IP-based deployment.
- madmail: add test-madmail command and E2E tests, with some selected madmail tests run by default.

### Miscellaneous Tasks

- release v0.8.0.

### Other

- fix log print out and consistent capitalization.

### Refactor

- [**breaking**] extract container module and standardise driver hooks.

## [0.7.5] - 2026-04-14

### Documentation

- note Zabbly Incus and refactor init prep.

### Fixes

- create venv per relay instead of in template.
- validate relay names to reject path-like arguments, and validate --source local paths.

### Miscellaneous Tasks

- release v0.7.5.

### Other

- remove superflous indirection of madmail repo url.

### Refactor

- use relay's scripts/initenv.sh for venv setup instead of custom venv and install commands.

## [0.7.4] - 2026-04-13

### Fixes

- incus: make launching of base setup image more robust and force labeling.
- doc: add note about possible incus failures.

### Miscellaneous Tasks

- release v0.7.4.

### Other

- README: some fixes.

## [0.7.3] - 2026-04-13

### Features / Changes

- cli: add --version option and show version in help string.
- cli: show version at top of deploy and test command output.

### Miscellaneous Tasks

- release v0.7.3.

## [0.7.2] - 2026-04-13

### CI

- releases run tests, and PRs runs tests..

### Miscellaneous Tasks

- release v0.7.2.

## [0.7.1] - 2026-04-13

### Miscellaneous Tasks

- revise automatic releasing to avoid amending local commits.
- release v0.7.1.
- release v0.7.1.

## [0.7.0] - 2026-04-13

### CI

- skip image export on cache hit in lxc-test.

### Documentation

- reformat README and add release automation script.

### Features / Changes

- better per-relay status, and generally more exact references in the output.
- remove all per-container state, and put it into the build container instead.
- move host setup instructions behind 'status --host', revise output.
- make_new_release.py checks for proper git state.
- make_new_release.py checks for proper git state.

### Fixes

- gate release on test suite, add skip-existing to PyPI publish.
- reusable workflow caching.
- add missing driver_base.py file.
- allow concurrent cmlxc runs, and prevent conflicts on ssh-config manipulations, allow drivers to participate in builder container preparation.

### Miscellaneous Tasks

- upgrade action dependencies for Node 24.
- upgrade action dependencies for Node 24.
- improve release script to also first run tests.
- reduce number of printed references, fix DNS issues.

### Other

- reorder README.

### Refactor

- [**breaking**] cli: shift driver specific CLI handling to driver modules.

## [0.6.4] - 2026-04-12

### Fixes

- add skip-existing to PyPI publish to tolerate re-tagged releases.

### Miscellaneous Tasks

- slightly better phrasing for "cmdeploy" relays.

## [0.6.3] - 2026-04-12

### Features / Changes

- commit a "lxc-test" workflow provider for helping other repositories to use lxc testing.
- require explicit --cmdeploy/--madmail SOURCE for init.
- require explicit --cmdeploy/--madmail SOURCE for init.

### Fixes

- make github actions deal more explicitely with ssh-key identities, and run from "cmlxc" directory to conftest.py gets picked up properly, and output is proper.
- disable services before caching relay image, and fix re-inject DNS config after cmdeploy, add some cross-relay DNS diagnostics. Also fix various workflow run issues, and fix image export step to handle incus adding .tar.gz extension automatically..
- optimize init and CI by avoiding redundant clones and exports.

### Miscellaneous Tasks

- ignore dist/ directory.
- add release workflow using OIDC/environments based on tagging, update workflow deps.
- add git-cliff configuration adapted from core.
- disable cancel-in-progress for Test workflow.
- define concurrency group for reusable lxc-test workflow.
- ensure cancel-in-progress is false.

### Other

- only install the debian dependencies needed for crypt_r compilation like cmdeploy does, also up image cache key for good measure.

### Refactor

- move Go toolchain install into builder init phase.

## [0.5.0] - 2026-04-12

### Features / Changes

- initial commit of cmlxc tool.

[0.15.0]: https://github.com/chatmail/cmlxc/compare/v0.14.7..v0.15.0
[0.14.7]: https://github.com/chatmail/cmlxc/compare/v0.14.6..v0.14.7
[0.14.6]: https://github.com/chatmail/cmlxc/compare/v0.14.5..v0.14.6
[0.14.5]: https://github.com/chatmail/cmlxc/compare/v0.14.4..v0.14.5
[0.14.4]: https://github.com/chatmail/cmlxc/compare/v0.14.3..v0.14.4
[0.14.3]: https://github.com/chatmail/cmlxc/compare/v0.14.2..v0.14.3
[0.14.2]: https://github.com/chatmail/cmlxc/compare/v0.14.1..v0.14.2
[0.14.1]: https://github.com/chatmail/cmlxc/compare/v0.14.0..v0.14.1
[0.14.0]: https://github.com/chatmail/cmlxc/compare/v0.13.5..v0.14.0
[0.13.5]: https://github.com/chatmail/cmlxc/compare/v0.13.4..v0.13.5
[0.13.4]: https://github.com/chatmail/cmlxc/compare/v0.13.3..v0.13.4
[0.13.3]: https://github.com/chatmail/cmlxc/compare/v0.13.2..v0.13.3
[0.13.2]: https://github.com/chatmail/cmlxc/compare/v0.13.1..v0.13.2
[0.13.1]: https://github.com/chatmail/cmlxc/compare/v0.13.0..v0.13.1
[0.13.0]: https://github.com/chatmail/cmlxc/compare/v0.12.0..v0.13.0
[0.12.0]: https://github.com/chatmail/cmlxc/compare/v0.11.0..v0.12.0
[0.11.0]: https://github.com/chatmail/cmlxc/compare/v0.10.0..v0.11.0
[0.10.0]: https://github.com/chatmail/cmlxc/compare/v0.9.0..v0.10.0
[0.9.0]: https://github.com/chatmail/cmlxc/compare/v0.8.1..v0.9.0
[0.8.1]: https://github.com/chatmail/cmlxc/compare/v0.8.0..v0.8.1
[0.8.0]: https://github.com/chatmail/cmlxc/compare/v0.7.5..v0.8.0
[0.7.5]: https://github.com/chatmail/cmlxc/compare/v0.7.4..v0.7.5
[0.7.4]: https://github.com/chatmail/cmlxc/compare/v0.7.3..v0.7.4
[0.7.3]: https://github.com/chatmail/cmlxc/compare/v0.7.2..v0.7.3
[0.7.2]: https://github.com/chatmail/cmlxc/compare/v0.7.1..v0.7.2
[0.7.1]: https://github.com/chatmail/cmlxc/compare/v0.7.0..v0.7.1
[0.7.0]: https://github.com/chatmail/cmlxc/compare/v0.6.4..v0.7.0
[0.6.4]: https://github.com/chatmail/cmlxc/compare/v0.6.3..v0.6.4
[0.6.3]: https://github.com/chatmail/cmlxc/compare/v0.5.0..v0.6.3

