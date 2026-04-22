"""Unit tests for Docker driver helpers."""

from inspect import signature

import pytest

from cmlxc.cli import DRIVER_BY_NAME, get_parser
from cmlxc.container import SetupError
from cmlxc.driver_base import Driver
from cmlxc.driver_docker import DockerDriver


@pytest.mark.parametrize("hook", ["on_init_relay", "run_deploy", "init_builder"])
def test_driver_hooks_match_base(hook):
    """Every driver's hooks must be callable the way the base class calls them."""
    base = signature(getattr(Driver, hook))
    for name, cls in DRIVER_BY_NAME.items():
        assert signature(getattr(cls, hook)) == base, f"{name}.{hook}"


def test_docker_deploy_subcommand_builds():
    args = get_parser().parse_args(["docker", "deploy", "dk0", "--source", "ghcr:main"])
    assert callable(args.func)


def test_docker_deploy_without_source_is_rejected():
    """A bare `docker deploy NAME` must not silently deploy nothing.

    As argparse accepts it the rejection must happens in configure_from_args
    """
    args = get_parser().parse_args(["docker", "deploy", "dk0"])
    assert args.source == ""
    driver = DockerDriver.__new__(DockerDriver)
    with pytest.raises(SetupError, match="Specify an image"):
        driver.configure_from_args(args)
