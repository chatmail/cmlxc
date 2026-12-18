"""Docker driver and management commands for cmlxc.

Contains the DockerDriver (``cmlxc docker deploy``).
"""

import os
import shlex
import subprocess
import time
from types import SimpleNamespace

from cmlxc.container import SetupError
from cmlxc.driver_base import Driver, parse_source
from cmlxc.driver_cmdeploy import (
    TEST_INI_OVERRIDES,
    CmdeployDriver,
    make_ini_script,
    run_test_cmdeploy,
    write_ini,
)
from cmlxc.driver_cmrelay import CMRELAY_BIN

DOCKER = "docker"
DOCKER_COMPOSE_SERVICE = "chatmail"
DOCKER_IMAGE_TAG = "chatmail-relay"
GHCR_IMAGE = "ghcr.io/chatmail/docker"
DEFAULT_COMPOSE_URL = (
    "https://raw.githubusercontent.com/chatmail/docker/main/docker-compose.yaml"
)

# -------------------------------------------------------------------
# Image helpers
# -------------------------------------------------------------------


def ensure_docker(ct):
    """Install Docker engine in container if not present."""
    if ct.bash_get("docker info >/dev/null 2>&1") is not None:
        return
    ct.bash("""
        mkdir -p /etc/apt/keyrings
        /usr/lib/apt/apt-helper download-file \
            https://download.docker.com/linux/debian/gpg \
            /etc/apt/keyrings/docker.asc
        echo "deb [arch=$(dpkg --print-architecture) \
            signed-by=/etc/apt/keyrings/docker.asc] \
            https://download.docker.com/linux/debian \
            $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
            > /etc/apt/sources.list.d/docker.list
        apt-get update -qq
        apt-get install -y -qq \
            docker-ce docker-ce-cli containerd.io docker-compose-plugin
        systemctl enable --now docker
    """)


def inject_image_from_host(ct, tag, out):
    """Pipe a locally-built image from the host Docker daemon into the relay."""
    out.print(f"  Injecting {tag} into {ct.shortname} ...")
    cmd = f"docker save {shlex.quote(tag)} | incus exec {ct.name} -- docker load"
    ret = out.shell(cmd)
    if ret:
        raise SetupError(f"Failed to inject {tag} into {ct.name}")
    ct.bash(f"docker tag {shlex.quote(tag)} {DOCKER_IMAGE_TAG}:latest")


def pull_image(ct, tag, out):
    """Pull a Docker image from GHCR into a container and tag it locally.

    Returns True on success.
    """
    ref = shlex.quote(f"{GHCR_IMAGE}:{tag}")
    ensure_docker(ct)
    out.print(f"  Pulling {ref} ...")
    try:
        ct.bash(f"docker pull {ref}")
    except subprocess.CalledProcessError:
        out.red(f"  Failed to pull {ref}")
        return False
    ct.bash(f"docker tag {ref} {DOCKER_IMAGE_TAG}:latest")
    return True


def get_image_label(ct, tag, label):
    """Return the value of *label* on image *tag*, or None."""
    value = ct.bash_get(
        f"docker inspect {tag} --format '{{{{index .Config.Labels \"{label}\"}}}}'"
    )
    return value.strip() if value and value.strip() else None


def get_image_label_sha(ct, tag):
    """Read the relay commit SHA from a Docker image's OCI labels."""
    return get_image_label(ct, tag, "org.opencontainers.image.revision")


def is_cmrelay_image(ct):
    """True if the deployed image runs cmrelay instead of cmdeploy."""
    tag = f"{DOCKER_IMAGE_TAG}:latest"
    return get_image_label(ct, tag, "com.chatmail.cmrelay.version") is not None


# -------------------------------------------------------------------
# Deployment driver
# -------------------------------------------------------------------


class DockerDriver(Driver):
    """Deploys chatmail relays via Docker Compose in LXC containers."""

    CLI_NAME = "docker"
    CLI_DOC = "Docker relay management (deploy)."
    DEFAULT_SOURCE_URL = CmdeployDriver.DEFAULT_SOURCE_URL
    REPO_NAME = CmdeployDriver.REPO_NAME
    # --source names a prebuilt image, not a git ref, so deploy does no
    # checkout.  DEFAULT_SOURCE_URL is only used by run_tests to check out the
    # relay repo to match the deployed image.
    SOURCE_IS_GIT_REF = False

    NESTING_CONFIG = {
        "security.nesting": "true",
        "security.syscalls.intercept.mknod": "true",
        "security.syscalls.intercept.setxattr": "true",
    }
    # CI runners have AppArmor enforcing, which blocks systemd inside
    # Docker-in-LXC. These overrides must not be used outside disposable CI.
    _CI_NESTING_EXTRA = {
        "security.privileged": "true",
        "raw.lxc": "lxc.apparmor.profile=unconfined",
    }

    @classmethod
    def get_nesting_config(cls, out=None):
        cfg = dict(cls.NESTING_CONFIG)
        # Exact match, not truthiness: os.environ.get("CI") is truthy for
        # "false" and "0", so a stray env var would silently switch on
        # privileged containers and unconfined apparmor.  Matches the
        # RUNNER_DEBUG == "1" check in cli.py.
        if os.environ.get("CI", "").lower() in ("true", "1"):
            if out is not None:
                out.red(
                    "  CI=1: launching PRIVILEGED container with apparmor"
                    " unconfined. Never do this outside disposable CI."
                )
            cfg.update(cls._CI_NESTING_EXTRA)
        return cfg

    @classmethod
    def source_arg_kwargs(cls):
        """Docker deploys from a prebuilt image, not a git ref.

        The inherited text advertises @ref, @latest, /path, ./path and
        URL@ref, none of which this driver implements.
        """
        return {
            "default": "",
            "help": (
                "Image to deploy: ghcr:TAG (pull from"
                f" {GHCR_IMAGE}) or docker:TAG (inject a locally built image"
                " from the host Docker daemon)."
            ),
        }

    def configure_from_args(self, args):
        """Resolve --source into the image the deploy should use.

        Runs inside the base make_cmd template, so argparse has already
        guaranteed that source exists on *args*.
        """
        self.ghcr_tag = None
        self.inject_tag = None

        source_str = args.source or ""
        if source_str.startswith("ghcr:"):
            self.ghcr_tag = source_str[len("ghcr:") :] or "main"
        elif source_str.startswith("docker:") and len(source_str) > len("docker:"):
            self.inject_tag = source_str[len("docker:") :]
        else:
            raise SetupError("Specify an image: --source docker:TAG or ghcr:TAG.")

    @classmethod
    def add_subcommand(cls, subparsers, shared, *, completer=None):
        """Register 'docker' with its 'deploy' sub-subcommand."""
        docker_parser = subparsers.add_parser(
            cls.CLI_NAME,
            description=cls.CLI_DOC,
            help=cls.CLI_DOC.split(".")[0],
            parents=[shared],
        )
        docker_parser.set_defaults(func=lambda args, out: docker_parser.print_help())
        docker_subs = docker_parser.add_subparsers(title="docker subcommands")

        deploy_p = docker_subs.add_parser(
            "deploy",
            description="Deploy a chatmail relay via Docker Compose.",
            help="Deploy a chatmail relay via Docker Compose",
            parents=[shared],
        )
        deploy_p.set_defaults(func=cls.make_cmd())
        cls.add_cli_options(deploy_p, completer=completer)

    def run_deploy(self, *, source, ipv4_only=False):
        """Deploy Docker Compose relay into an LXC container.

        *source* is always None here (SOURCE_IS_GIT_REF is False); the image
        to deploy was resolved by configure_from_args.
        """
        with self.out.section(f"Preparing container: {self.ct.shortname}"):
            self.ct.ensure(
                ipv4_only=ipv4_only,
                extra_config=self.get_nesting_config(self.out),
            )

        t_total = time.time()
        self.deploy()
        elapsed = time.time() - t_total
        self.out.section_line(f"deploy docker complete ({elapsed:.1f}s)")

    def deploy(self):
        """Deploy chatmail via Docker Compose."""
        self.ct.check_deploy_lock(DOCKER)
        self.ix.write_ssh_config()

        dns_ct = self.get_dns_container()
        # The relay resolves *.localchat through the DNS container, same as a
        # cmdeploy relay. DHCP's resolver knows nothing about that zone.
        self.ct.setup_resolvconf_localchat_nameserver(dns_ct.ipv4)

        with self.out.section("Installing Docker in relay"):
            ensure_docker(self.ct)

        if self.ghcr_tag:
            with self.out.section(f"Pulling image from GHCR ({self.ghcr_tag})"):
                if not pull_image(self.ct, self.ghcr_tag, self.out):
                    raise SetupError(f"Failed to pull {GHCR_IMAGE}:{self.ghcr_tag}")
        else:
            with self.out.section(f"Injecting image ({self.inject_tag})"):
                inject_image_from_host(self.ct, self.inject_tag, self.out)
        if not is_cmrelay_image(self.ct):
            raise SetupError(
                "Not a cmrelay image (label com.chatmail.cmrelay.version)."
            )

        with self.out.section("Fetching compose file"):
            self._fetch_compose_file()

        # Register domain after the pull so set_dns_records()'s recursor cache
        # wipe doesn't break public DNS resolution during the image pull.
        dns_ct.set_dns_records(
            self.ct.domain, f"{self.ct.domain}. 3600 IN A {self.ct.ipv4}"
        )

        with self.out.section("Preparing chatmail.ini"):
            self._write_host_ini()

        with self.out.section("Starting Docker Compose"):
            self._start_compose()

        with self.out.section("Waiting for healthcheck"):
            self._wait_healthy()

        with self.out.section("Loading DNS zone"):
            self._load_dns(dns_ct)

        desc = f"ghcr:{self.ghcr_tag}" if self.ghcr_tag else f"docker:{self.inject_tag}"
        sha = get_image_label_sha(self.ct, f"{DOCKER_IMAGE_TAG}:latest")
        if sha:
            desc += f" (relay {sha[:12]})"
        source = SimpleNamespace(description=desc)
        # "dns", not "ipv4": this deploy does full DNS (both set_dns_records
        # calls above plus zone extraction).  Driver.__init__ reads the label
        # back into self.type, and test_cmdeploy_cmd skips cross-relay MX
        # verification for any relay whose type is not "dns".
        self.ct.write_deploy_state(DOCKER, source=source, deploy_type="dns")

    def _fetch_compose_file(self):
        """Download docker-compose.yaml into the relay; raise SetupError on failure."""
        dest = "/opt/chatmail-docker/docker-compose.yaml"
        self.ct.bash("mkdir -p /opt/chatmail-docker")
        # apt-helper is always present (part of apt); avoids installing curl/wget.
        result = self.ct.bash_get(
            f"/usr/lib/apt/apt-helper download-file {DEFAULT_COMPOSE_URL} {dest} 2>&1"
        )
        if result is None:
            raise SetupError(f"Failed to fetch compose file from {DEFAULT_COMPOSE_URL}")

    def _write_host_ini(self):
        """Write chatmail.ini into the relay via the Docker image's Python."""
        ini_path = "/srv/chatmail/chatmail.ini"
        overrides = dict(TEST_INI_OVERRIDES)
        if self.ct.is_ipv6_disabled:
            overrides["disable_ipv6"] = "True"
        script = make_ini_script(self.ct.domain, ini_path, overrides)
        # cmrelay's own python, the one that has chatmaild, is in its shebang
        python = self.ct.bash(
            f"docker run --rm --entrypoint head {DOCKER_IMAGE_TAG}:latest"
            f" -1 {CMRELAY_BIN}"
        ).strip()[2:]
        self.ct.bash(f"""
            mkdir -p /srv/chatmail
            docker run --rm \\
                --entrypoint {python} \\
                -v /srv/chatmail:/srv/chatmail \\
                {DOCKER_IMAGE_TAG}:latest \\
                -c "
{script}
"
        """)

    def _start_compose(self):
        """Write .env, compose override, copy compose file, and start."""
        self.ct.bash(f"""
            mkdir -p /opt/chatmail-docker
            cd /opt/chatmail-docker
            cat > .env <<'DOTENV'
MAIL_DOMAIN={self.ct.domain}
CHATMAIL_IMAGE=chatmail-relay:latest
DOTENV
        """)
        # NOTE: do NOT add `privileged: true` here as it causes Docker to mount a
        # fresh devtmpfs and request `a *:* rwm` in the sub-cgroup, which cgroup v2's
        # hierarchical eBPF filter on the parent LXC container denies, breaking
        # /dev/null access for Dovecot.
        self.ct.bash("""
            cat > /opt/chatmail-docker/docker-compose.override.yaml <<'OVERRIDE'
services:
  chatmail:
    volumes:
      - /srv/chatmail/chatmail.ini:/etc/chatmail/chatmail.ini
OVERRIDE
        """)

        self.ct.bash("""
            cd /opt/chatmail-docker
            docker compose down -v 2>/dev/null || true
            docker compose up -d --no-build
        """)

    def _wait_healthy(self, timeout=180, interval=5):
        """Poll Docker healthcheck until healthy or timeout."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self.ct.bash_get(
                f"docker inspect {DOCKER_COMPOSE_SERVICE}"
                " --format '{{.State.Health.Status}}' 2>/dev/null"
            )
            if status and status.strip() == "healthy":
                self.out.print("  Container healthy.")
                return
            time.sleep(interval)
        raise SetupError(f"Docker container not healthy after {timeout}s")

    def _load_dns(self, dns_ct):
        """Extract DNS zone from Docker container and load into PowerDNS."""
        tmp = "/tmp/localchat-forward.conf"
        self.ct.push_file_content(
            tmp,
            f"""
            server:
              domain-insecure: "localchat"

            forward-zone:
              name: "localchat"
              forward-addr: {dns_ct.ipv4}
            """,
        )
        svc = DOCKER_COMPOSE_SERVICE
        self.ct.bash(
            f"docker cp {tmp} {svc}:/etc/unbound/unbound.conf.d/localchat-forward.conf"
            f" && docker exec {svc} systemctl restart unbound"
        )
        # the deploy's fallback 9.9.9.9 answers NXDOMAIN for localchat;
        # write in place because docker bind-mounts resolv.conf
        self.ct.bash(
            f"docker exec {svc} sh -c"
            f" 'printf \"nameserver {dns_ct.ipv4}\\n\" >/etc/resolv.conf'"
        )
        zone_content = self.ct.bash_get(
            f"docker exec {svc} sh -c 'cmrelay dns --zonefile /root/chatmail.zone"
            " >/root/dns.log 2>&1 && cat /root/chatmail.zone'"
        )
        if not zone_content:
            log = self.ct.bash_get(f"docker exec {svc} cat /root/dns.log")
            raise SetupError(f"cmrelay dns failed in {svc}:\n{log}")
        dns_ct.set_dns_records(self.ct.domain, zone_content)
        # same as deploy-cmrelay: pick up the records just published
        self.ct.bash(f"docker exec {svc} systemctl restart unbound filtermail-incoming")

    def _setup_docker_ssh_forwarding(self):
        """Rewrite authorized_keys on the LXC host to forward SSH into Docker.

        Tests use SSHExec (execnet over SSH) which lands on the LXC host.
        Services (dovecot, opendkim, postfix) run inside the Docker container.
        By wrapping the builder key with command="docker exec ...", every SSH
        session transparently enters the container.  The LXC host itself is
        managed via incus exec, so losing direct SSH access is fine.

        A wrapper script is needed because $SSH_ORIGINAL_COMMAND contains
        shell metacharacters (quotes, parens) from execnet's python bootstrap.
        Bare $SSH_ORIGINAL_COMMAND expansion would mangle them; bash -c with
        double-quoted expansion preserves the command correctly.
        """
        self.ct.push_file_content(
            "/usr/local/bin/docker-ssh-forward",
            f'#!/bin/bash\nexec docker exec -i {DOCKER_COMPOSE_SERVICE} bash -c "$SSH_ORIGINAL_COMMAND"',
            mode="755",
        )
        pub_key = self.ct.incus.ssh_key_path.with_suffix(".pub").read_text().strip()
        self.ct.bash("mkdir -p /root/.ssh && chmod 700 /root/.ssh")
        self.ct.push_file_content(
            "/root/.ssh/authorized_keys",
            f'command="/usr/local/bin/docker-ssh-forward" {pub_key}',
            mode="600",
        )

    def on_init_relay(self, repo_path, tag):
        """Build the builder venv that run_tests needs."""
        self.out.print(f"  Running scripts/initenv.sh for {self.ct.shortname} ...")
        self.bld_ct.bash(f"cd {repo_path} && bash scripts/initenv.sh")

    def run_tests(self, second_domain=None):
        """Execute the cmdeploy test suite against the Docker relay.

        The builder checkout must match the relay image so that
        ``test_deployed_state`` (which compares local ``git rev-parse HEAD``
        against ``/etc/chatmail-version``) passes.  When the venv already
        exists from a prior deploy, re-checkout if the current SHA differs
        from the image SHA.

        """
        with self.out.section("cmdeploytest"):
            self._setup_docker_ssh_forwarding()
            self.bld_ct.write_relay_ssh_config(self.ct)

            ref = get_image_label_sha(self.ct, f"{DOCKER_IMAGE_TAG}:latest") or "main"
            venv_exists = self.bld_ct.bash_get(f"test -d {self.venv_path}") is not None
            if not venv_exists:
                self.out.print(
                    f"  Venv missing, initializing builder for {self.ct.shortname} ..."
                )
                source = parse_source(f"@{ref}", self.DEFAULT_SOURCE_URL)
                self.init_builder(source)

            # execnet starts python3 in the container, which the cmrelay image lacks
            self.ct.bash(
                f"docker exec {DOCKER_COMPOSE_SERVICE} sh -c 'command -v python3"
                " || { apt-get update -qq && apt-get install -qq -y"
                " --no-install-recommends python3; }'"
            )
            extra_env = {
                "CHATMAIL_STATUS_CMD": "cmrelay status",
                "CHATMAIL_VERSION_COMMIT": ref,
            }

            self.out.print("Preparing chatmail.ini on builder ...")
            write_ini(
                self.bld_ct,
                self.ct,
                self.ct.domain,
                disable_ipv6=self.ct.is_ipv6_disabled,
            )
            return run_test_cmdeploy(
                self, self.get_test_domain_or_ip(), second_domain, extra_env
            )
