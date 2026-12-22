"""Docker driver for cmlxc (``cmlxc deploy-docker``).

Runs a cmrelay-based chatmail/docker image with its Docker Compose file
inside the relay container.
"""

import argparse
import os
import shlex
import time
from types import SimpleNamespace

from cmlxc.container import SetupError
from cmlxc.driver_base import Driver
from cmlxc.driver_cmdeploy import CmdeployDriver, get_ini_overrides
from cmlxc.driver_cmrelay import CMRELAY_BIN, run_tests_at

DOCKER = "docker"
SERVICE = "chatmail"
IMAGE = "chatmail-relay:latest"
GHCR_IMAGE = "ghcr.io/chatmail/docker"
COMPOSE_DIR = "/opt/chatmail-docker"
COMPOSE_URL = (
    "https://raw.githubusercontent.com/chatmail/docker/main/docker-compose.yaml"
)
INI_DIR = "/srv/chatmail"

NESTING_CONFIG = {
    "security.nesting": "true",
    "security.syscalls.intercept.mknod": "true",
    "security.syscalls.intercept.setxattr": "true",
}
# CI runners enforce AppArmor, which blocks systemd in Docker-in-LXC.
CI_NESTING_EXTRA = {
    "security.privileged": "true",
    "raw.lxc": "lxc.apparmor.profile=unconfined",
}


def parse_image(value):
    """Return (kind, tag) for a --source of the form ghcr:TAG or docker:TAG."""
    kind, _, tag = value.partition(":")
    if kind not in ("ghcr", "docker") or not tag:
        raise argparse.ArgumentTypeError(f"{value!r} is not ghcr:TAG or docker:TAG")
    return kind, tag


def ensure_docker(ct):
    """Install Docker engine in container if not present."""
    if ct.bash("docker info >/dev/null 2>&1", check=False) is not None:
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


def image_label(ct, label):
    template = f'{{{{index .Config.Labels "{label}"}}}}'
    return ct.bash(f"docker inspect {IMAGE} --format '{template}'", check=False) or None


class DockerDriver(Driver):
    """Deploys cmrelay-based chatmail/docker images with Docker Compose."""

    CLI_NAME = "deploy-docker"
    CLI_DOC = "Deploy a relay from a cmrelay-based chatmail/docker image."
    DEFAULT_SOURCE_URL = CmdeployDriver.DEFAULT_SOURCE_URL
    REPO_NAME = CmdeployDriver.REPO_NAME
    SOURCE_ARG = {
        "required": True,
        "type": parse_image,
        "help": (
            f"Image to deploy: ghcr:TAG pulls {GHCR_IMAGE}:TAG,"
            " docker:TAG injects TAG from the host Docker daemon."
        ),
    }

    def configure_from_args(self, args):
        self.image_kind, self.image_tag = args.source

    def run_deploy(self, *, source, ipv4_only):
        config = dict(NESTING_CONFIG)
        if os.environ.get("CI") == "true":
            self.out.red("  CI=true: launching a PRIVILEGED container, AppArmor off.")
            config.update(CI_NESTING_EXTRA)
        with self.out.section(f"Preparing container: {self.ct.shortname}"):
            self.ct.ensure(ipv4_only=ipv4_only, extra_config=config)
        started = time.time()
        self.deploy()
        self.out.section_line(f"deploy docker complete ({time.time() - started:.1f}s)")

    def deploy(self):
        self.ct.check_deploy_lock(DOCKER)
        self.ix.write_ssh_config()
        dns_ct = self.get_dns_container()
        self.ct.setup_resolvconf_localchat_nameserver(dns_ct.ipv4)

        with self.out.section("Installing Docker in relay"):
            ensure_docker(self.ct)
        with self.out.section(f"Loading image {self.image_kind}:{self.image_tag}"):
            self._load_image()
        if image_label(self.ct, "com.chatmail.cmrelay.version") is None:
            raise SetupError("Not a cmrelay image (no com.chatmail.cmrelay.version).")
        with self.out.section("Fetching compose file"):
            # apt-helper comes with apt, so the relay needs no curl
            fetch = (
                f"mkdir -p {COMPOSE_DIR} && /usr/lib/apt/apt-helper download-file"
                f" {COMPOSE_URL} {COMPOSE_DIR}/docker-compose.yaml"
            )
            if self.ct.bash(fetch, check=False) is None:
                raise SetupError(f"Failed to fetch {COMPOSE_URL}")

        # after the downloads, as set_dns_records wipes the recursor cache
        dns_ct.set_dns_records(
            self.ct.domain, f"{self.ct.domain}. 3600 IN A {self.ct.ipv4}"
        )

        with self.out.section("Preparing chatmail.ini"):
            self._write_ini()
        with self.out.section("Starting Docker Compose"):
            self._start_compose()
        with self.out.section("Waiting for healthcheck"):
            self._wait_healthy()
        with self.out.section("Loading DNS zone"):
            self._load_dns(dns_ct)

        description = f"{self.image_kind}:{self.image_tag}"
        commit = image_label(self.ct, "org.opencontainers.image.revision")
        if commit:
            description += f" (relay {commit[:12]})"
        self.ct.write_deploy_state(
            DOCKER,
            source=SimpleNamespace(description=description),
            deploy_type=self.type,
        )

    def _load_image(self):
        """Pull the image from GHCR or inject it from the host, and tag it as IMAGE."""
        if self.image_kind == "ghcr":
            ref = shlex.quote(f"{GHCR_IMAGE}:{self.image_tag}")
            load = f"incus exec {self.ct.name} -- docker pull {ref}"
        else:
            ref = shlex.quote(self.image_tag)
            load = f"docker save {ref} | incus exec {self.ct.name} -- docker load"
        if self.out.shell(load):
            raise SetupError(f"Failed to load {self.image_kind}:{self.image_tag}")
        self.ct.bash(f"docker tag {ref} {IMAGE}")

    def _write_ini(self):
        """Write the test chatmail.ini with the chatmaild of the image's cmrelay."""
        overrides = get_ini_overrides(
            self.ct.domain, disable_ipv6=self.ct.is_ipv6_disabled
        )
        self.ct.bash(f"mkdir -p {INI_DIR}")
        self.ct.push_file_content(
            f"{INI_DIR}/write-ini.py",
            "from pathlib import Path\n"
            "from chatmaild.config import write_initial_config\n"
            f"write_initial_config(Path('{INI_DIR}/chatmail.ini'),"
            f" {self.ct.domain!r}, {overrides!r})\n",
        )
        # cmrelay's python, named in its shebang, has chatmaild
        python = f'"$(sed -n 1s/^#!//p {CMRELAY_BIN})"'
        self.ct.bash(
            f"docker run --rm -v {INI_DIR}:{INI_DIR} --entrypoint sh {IMAGE}"
            f" -c 'exec {python} {INI_DIR}/write-ini.py'"
        )

    def _start_compose(self):
        """Mount the test chatmail.ini and start the service with empty volumes."""
        # privileged: true in the override would cost Dovecot its /dev/null in LXC
        self.ct.bash(f"""
            cd {COMPOSE_DIR}
            printf 'MAIL_DOMAIN={self.ct.domain}\\nCHATMAIL_IMAGE={IMAGE}\\n' >.env
            cat >docker-compose.override.yaml <<'OVERRIDE'
            services:
              {SERVICE}:
                volumes:
                  - {INI_DIR}/chatmail.ini:/etc/chatmail/chatmail.ini
            OVERRIDE
            docker compose down -v 2>/dev/null || true
            docker compose up -d --no-build
        """)

    def _wait_healthy(self, timeout=180, interval=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self.ct.bash(
                f"docker inspect {SERVICE} --format '{{{{.State.Health.Status}}}}'",
                check=False,
            )
            if status == "healthy":
                self.out.print("  Container healthy.")
                return
            time.sleep(interval)
        raise SetupError(f"Docker container not healthy after {timeout}s")

    def _load_dns(self, dns_ct):
        """Forward localchat to the DNS container, then publish cmrelay's zone."""
        forward_conf = "/tmp/localchat-forward.conf"
        self.ct.push_file_content(
            forward_conf,
            f"""
            server:
              domain-insecure: "localchat"

            forward-zone:
              name: "localchat"
              forward-addr: {dns_ct.ipv4}
            """,
        )
        self.ct.bash(
            f"docker cp {forward_conf} {SERVICE}:/etc/unbound/unbound.conf.d/localchat-forward.conf"
            f" && docker exec {SERVICE} systemctl restart unbound"
        )
        # the deploy's fallback 9.9.9.9 answers NXDOMAIN for localchat;
        # write in place because docker bind-mounts resolv.conf
        self.ct.bash(
            f"docker exec {SERVICE} sh -c"
            f" 'printf \"nameserver {dns_ct.ipv4}\\n\" >/etc/resolv.conf'"
        )
        zone = self.ct.bash(
            f"docker exec {SERVICE} sh -c 'cmrelay dns --zonefile /root/chatmail.zone"
            " >/root/dns.log 2>&1 && cat /root/chatmail.zone'",
            check=False,
        )
        if not zone:
            log = self.ct.bash(f"docker exec {SERVICE} cat /root/dns.log", check=False)
            raise SetupError(f"cmrelay dns failed in {SERVICE}:\n{log}")
        dns_ct.set_dns_records(self.ct.domain, zone)
        self.ct.bash(
            f"docker exec {SERVICE} systemctl restart unbound filtermail-incoming"
        )

    def _forward_ssh_into_service(self):
        """Make SSH sessions on the relay run inside the service, where the tests expect it."""
        # bash -c "$SSH_ORIGINAL_COMMAND" keeps the quotes of execnet's bootstrap intact
        self.ct.push_file_content(
            "/usr/local/bin/docker-ssh-forward",
            f'#!/bin/bash\nexec docker exec -i {SERVICE} bash -c "$SSH_ORIGINAL_COMMAND"',
            mode="755",
        )
        pub_key = self.ix.ssh_key_path.with_suffix(".pub").read_text().strip()
        self.ct.bash("mkdir -p /root/.ssh && chmod 700 /root/.ssh")
        self.ct.push_file_content(
            "/root/.ssh/authorized_keys",
            f'command="/usr/local/bin/docker-ssh-forward" {pub_key}',
            mode="600",
        )

    def run_tests(self, second_domain=None):
        """Run chatmail/relay's tests at the image's relay commit."""
        self._forward_ssh_into_service()
        self.bld_ct.write_relay_ssh_config(self.ct)
        # execnet starts python3 in the service, which the cmrelay image lacks
        self.ct.bash(
            f"docker exec {SERVICE} sh -c 'command -v python3"
            " || { apt-get update -qq && apt-get install -qq -y"
            " --no-install-recommends python3; }'"
        )
        commit = image_label(self.ct, "org.opencontainers.image.revision")
        return run_tests_at(self, commit, second_domain)
