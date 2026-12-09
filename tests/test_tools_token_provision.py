from argparse import Namespace
from pathlib import Path
import re

import pytest

from scripts.product_ops import provision_tools_token


def test_token_provision_is_private_and_idempotent(tmp_path, capsys):
    path = tmp_path / ".env"
    path.write_bytes(b"OTHER=keep\r\nNETOPS_TOOLS_TOKEN=\r\n")
    path.chmod(0o600)
    args = Namespace(env_file=path)
    provision_tools_token(args)
    created = path.read_bytes()
    if not re.fullmatch(rb"OTHER=keep\r\nNETOPS_TOOLS_TOKEN=[0-9a-f]{64}\r\n", created):
        pytest.fail("Token was not provisioned in the expected format")
    provision_tools_token(args)
    preserved = path.read_bytes() == created
    assert preserved
    if re.search(r"[0-9a-f]{64}", capsys.readouterr().out):
        pytest.fail("Provisioner wrote token material to stdout")


def test_token_provision_refuses_duplicate_entries(tmp_path):
    path = Path(tmp_path, ".env")
    path.write_bytes(b"NETOPS_TOOLS_TOKEN=\nNETOPS_TOOLS_TOKEN=\n")
    path.chmod(0o600)
    with pytest.raises(SystemExit, match="duplicate"):
        provision_tools_token(Namespace(env_file=path))
