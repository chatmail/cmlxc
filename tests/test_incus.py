"""Lightweight unit tests for pure logic in cmlxc.incus."""

import ipaddress
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from cmlxc.container import (
    LABEL_KEY,
    BuilderContainer,
    DNSContainer,
    RelayContainer,
    SetupError,
    _extract_ip,
    address_records,
    format_ssh_config,
)
from cmlxc.driver_cmdeploy import CmdeployDriver, verify_dual_stack_zone
from cmlxc.driver_madmail import MadmailDriver
from cmlxc.incus import (
    Incus,
    _is_ip_address,
)
from cmlxc.output import Out

needs_incus = pytest.mark.skipif(
    shutil.which("incus") is None,
    reason="queries container state through the incus binary",
)


@pytest.fixture(scope="module")
def ix():
    return Incus(Out())


def test_extract_ip():
    net = {
        "lo": {
            "addresses": [
                {"family": "inet", "address": "127.0.0.1", "scope": "global"},
            ]
        },
        "eth0": {
            "addresses": [
                {"family": "inet", "address": "10.0.0.5", "scope": "global"},
                {"family": "inet6", "address": "fd42::1", "scope": "global"},
                {"family": "inet", "address": "169.254.1.1", "scope": "link"},
            ]
        },
    }
    assert _extract_ip(net, "inet") == "10.0.0.5"
    assert _extract_ip(net, "inet6") == "fd42::1"
    # loopback is skipped even when its scope is global
    assert _extract_ip({"lo": net["lo"]}) is None
    # link-local only → None
    link_only = {"eth0": {"addresses": [net["eth0"]["addresses"][2]]}}
    assert _extract_ip(link_only) is None
    # empty dict → None
    assert _extract_ip({}) is None


def test_extract_ip_subnet_filter():
    # docker0 comes first, so an unfiltered pick returns the wrong address;
    # this is the existential reason for the subnet filter.
    net = {
        "docker0": {
            "addresses": [
                {"family": "inet", "address": "172.17.0.1", "scope": "global"},
            ]
        },
        "eth0": {
            "addresses": [
                {"family": "inet", "address": "10.0.0.5", "scope": "global"},
            ]
        },
    }
    bridge = ipaddress.ip_network("10.0.0.0/24")
    assert _extract_ip(net, "inet") == "172.17.0.1"
    assert _extract_ip(net, "inet", subnet=bridge) == "10.0.0.5"
    # nothing in the bridge subnet, other than a docker address -> None
    only_docker = {"docker0": net["docker0"]}
    assert _extract_ip(only_docker, "inet", subnet=bridge) is None
    # subnet=None keeps unfiltered behaviour
    assert _extract_ip(net, "inet", subnet=None) == "172.17.0.1"


def test_address_records(ix):
    ct = RelayContainer(ix, "t0")
    ct.ipv4 = "10.0.0.5"
    ct.ipv6 = "fd42::1"
    assert address_records(ct) == (
        "_t0.localchat. 3600 IN A 10.0.0.5\n_t0.localchat. 3600 IN AAAA fd42::1\n"
    )
    # v4-only container -> A record only
    ct.ipv6 = None
    assert address_records(ct) == "_t0.localchat. 3600 IN A 10.0.0.5\n"


def test_verify_dual_stack_zone(ix):
    ct = RelayContainer(ix, "t0")
    ct.ipv6 = "fd42::1"
    # dual-stack without AAAA
    with pytest.raises(SetupError, match="no AAAA"):
        verify_dual_stack_zone(ct, "_t0.localchat. 3600 IN A 10.0.0.5\n")
    verify_dual_stack_zone(ct, "_t0.localchat. 3600 IN AAAA fd42::1\n")
    # v4-only relay
    ct.ipv6 = None
    verify_dual_stack_zone(ct, "_t0.localchat. 3600 IN A 10.0.0.5\n")


def test_is_ip_address():
    assert _is_ip_address("10.0.0.1") is True
    assert _is_ip_address("fd42::1") is True
    assert _is_ip_address("_t0.localchat") is False
    assert _is_ip_address("hostname") is False


def test_get_container_name():
    assert Incus.get_container_name("cm0") == "cm0-localchat"
    assert Incus.get_container_name("cm0-localchat") == "cm0-localchat"


def test_get_host_nameservers(ix, tmp_path):
    stub = tmp_path / "stub-resolv.conf"
    stub.write_text("nameserver 127.0.0.53\nnameserver 127.0.1.1\nnameserver ::1\n")
    upstream = tmp_path / "resolv.conf"
    upstream.write_text(
        "# uplink\nnameserver 192.0.2.1\nnameserver fe80::1%wlp3s0\nnameserver 192.0.2.1\n"
    )
    paths = [tmp_path / "missing", stub, upstream]
    assert ix.get_host_nameservers(paths) == ["192.0.2.1"]
    with pytest.raises(SetupError, match="loopback"):
        ix.get_host_nameservers(paths[:2])


def test_relay_container_naming(ix):
    ct = RelayContainer(ix, "t0")
    assert ct.shortname == "t0"
    assert ct.name == "t0-localchat"
    assert ct.domain == "_t0.localchat"
    # repo and venv paths on builder
    assert ct.get_repo_path("cmdeploy") == "/root/relays/cmdeploy-t0"
    assert ct.get_venv_path("cmdeploy") == "/root/relays/cmdeploy-t0/venv"


def test_typed_container_constructors(ix):
    assert isinstance(DNSContainer(ix), DNSContainer)
    assert isinstance(BuilderContainer(ix), BuilderContainer)
    ct = ix.get_relay_container("t0")
    assert isinstance(ct, RelayContainer)
    assert ct.shortname == "t0"


def test_format_ssh_config():
    containers = [
        {"name": "t0-localchat", "ip": "10.0.0.5", "domain": "_t0.localchat"},
        {"name": "ns-localchat", "ip": None, "domain": "ns.localchat"},
    ]
    text = format_ssh_config(containers, "/tmp/id_test")
    assert "Host t0-localchat _t0.localchat 10.0.0.5 _t0" in text
    assert "Hostname 10.0.0.5" in text
    assert "IdentityFile /tmp/id_test" in text
    # container without IP is skipped
    assert "ns-localchat" not in text


def test_relay_launch_writes_host_nameservers():
    class RecordingIncus(Incus):
        calls = []

        def get_host_nameservers(self):
            return ["10.0.0.1", "10.0.0.2"]

        def run(self, args, check=True, input=None):
            self.calls.append(args)
            images = '[{"aliases": [{"name": "localchat-base"}]}]'
            stdout = images if args[0] == "image" else ""
            return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr="")

    incus = RecordingIncus(Out())
    RelayContainer(incus, "t0").launch()
    script = incus.calls[-1][-1]
    assert r"'nameserver 10.0.0.1\nnameserver 10.0.0.2\n' > /etc/resolv.conf" in script


@needs_incus
def test_check_deploy_lock(ix):
    ct = RelayContainer(ix, "deploylock-test")
    # no prior state — should not raise
    ct.check_deploy_lock("cmdeploy")

    # same driver — should not raise
    ct._deploy_state_override = {"driver": "cmdeploy", "timestamp": "now"}
    original = ct.get_deploy_state
    ct.get_deploy_state = lambda: ct._deploy_state_override
    ct.check_deploy_lock("cmdeploy")

    # different driver — should raise
    ct._deploy_state_override = {"driver": "madmail", "timestamp": "now"}
    with pytest.raises(SetupError, match="madmail"):
        ct.check_deploy_lock("cmdeploy")

    ct.get_deploy_state = original


@needs_incus
def test_deploy_type_defaults(ix):
    ct = RelayContainer(ix, "type-test")
    out = Out()
    assert CmdeployDriver(ct, out).type == "dns"
    assert MadmailDriver(ct, out).type == "ipv4"


def test_madmail_prep_builder_installs_no_build_tools(ix):
    scripts = []
    bld_ct = SimpleNamespace(
        bash=lambda script, check=True: scripts.append(script) or ""
    )
    MadmailDriver.prep_builder(ix, Out(), bld_ct)
    assert scripts
    assert not [s for s in scripts if "rustup" in s or "nodesource" in s]


def test_list_managed_skips_containers_being_created():
    class Listed(Incus):
        def run_json(self, args):
            # incus lists a container that is being created with null config and state
            managed = {"name": "cm0", "config": {LABEL_KEY: "true"}, "state": None}
            return [{"name": "other", "config": None, "state": None}, managed]

    [ct] = Listed(Out()).list_managed()
    assert ct["name"] == "cm0" and ct["ip"] is None
