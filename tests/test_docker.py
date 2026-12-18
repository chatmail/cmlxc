"""Tests for the docker driver's --source handling."""

import argparse

import pytest

from cmlxc.cli import get_parser
from cmlxc.driver_docker import parse_image


def test_deploy_docker_source():
    parser = get_parser()
    args = parser.parse_args(["deploy-docker", "dk0", "--source", "ghcr:cmrelay"])
    assert args.source == ("ghcr", "cmrelay")
    args = parser.parse_args(["deploy-docker", "dk0", "--source", "docker:relay:dev"])
    assert args.source == ("docker", "relay:dev")
    # a bare deploy has no image to deploy
    with pytest.raises(SystemExit):
        parser.parse_args(["deploy-docker", "dk0"])


@pytest.mark.parametrize("value", ["ghcr:", "docker:", "cmrelay", "@main"])
def test_parse_image_rejects(value):
    with pytest.raises(argparse.ArgumentTypeError):
        parse_image(value)
