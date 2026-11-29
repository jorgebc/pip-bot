"""Tests for the EmulationStation systemd service wrapper."""

import subprocess
from unittest.mock import MagicMock, patch

import pytest

from services.retropie import control_retropie_service, control_retropie_service_async


class TestControlRetropieService:
    """Tests for allowlisted EmulationStation systemd actions."""

    @pytest.mark.parametrize("action", ["start", "stop"])
    @patch("services.retropie.subprocess.run")
    def test_control_action_uses_fixed_argument_list(self, mock_run, action):
        """Mutating actions use sudo and the fixed systemctl path without a shell."""
        mock_run.return_value = MagicMock(returncode=0, stdout="")

        control_retropie_service(action)

        mock_run.assert_called_once_with(
            ["sudo", "/usr/bin/systemctl", action, "retropie-es"],
            check=True,
            capture_output=True,
            text=True,
            shell=False,
            timeout=40,
        )

    @patch("services.retropie.subprocess.run")
    def test_invalid_action_is_rejected_before_execution(self, mock_run):
        """An action outside the allowlist never reaches subprocess."""
        with pytest.raises(ValueError, match="Unsupported RetroPie action"):
            control_retropie_service("restart")

        mock_run.assert_not_called()

    @pytest.mark.parametrize(
        ("state", "returncode", "expected"),
        [("active", 0, "activo"), ("inactive", 3, "parado")],
    )
    @patch("services.retropie.subprocess.run")
    def test_status_translates_systemd_state(self, mock_run, state, returncode, expected):
        """Known active and inactive systemd states have readable Spanish results."""
        mock_run.return_value = MagicMock(
            returncode=returncode,
            stdout=f"{state}\n",
            stderr="",
        )

        assert control_retropie_service("status") == expected
        mock_run.assert_called_once_with(
            ["sudo", "/usr/bin/systemctl", "is-active", "retropie-es"],
            check=False,
            capture_output=True,
            text=True,
            shell=False,
            timeout=40,
        )

    @pytest.mark.parametrize("state", ["failed", "activating", "deactivating", "unknown"])
    @patch("services.retropie.subprocess.run")
    def test_unexpected_status_is_reported_as_error(self, mock_run, state):
        """Transient or failed states are not presented as stopped."""
        mock_run.return_value = MagicMock(returncode=4, stdout=f"{state}\n", stderr="")

        with pytest.raises(RuntimeError, match="unexpected EmulationStation service state"):
            control_retropie_service("status")

    @patch("services.retropie.subprocess.run")
    def test_operation_failure_is_propagated(self, mock_run):
        """A non-zero mutation action is surfaced as CalledProcessError."""
        mock_run.side_effect = subprocess.CalledProcessError(
            returncode=1,
            cmd=["sudo", "/usr/bin/systemctl", "start", "retropie-es"],
            stderr="permission denied",
        )

        with pytest.raises(subprocess.CalledProcessError):
            control_retropie_service("start")

    @patch("services.retropie.subprocess.run")
    def test_missing_executable_is_propagated(self, mock_run):
        """Missing sudo or systemctl is reported explicitly."""
        mock_run.side_effect = FileNotFoundError("sudo not found")

        with pytest.raises(FileNotFoundError):
            control_retropie_service("stop")

    @patch("services.retropie.subprocess.run")
    def test_timeout_is_propagated(self, mock_run):
        """A hanging systemctl call is bounded by the subprocess timeout."""
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="systemctl", timeout=40)

        with pytest.raises(subprocess.TimeoutExpired):
            control_retropie_service("start")

    @patch("services.retropie.subprocess.run")
    def test_os_error_is_propagated(self, mock_run):
        """Other execution errors are propagated without hiding their type."""
        mock_run.side_effect = OSError("cannot execute")

        with pytest.raises(OSError, match="cannot execute"):
            control_retropie_service("stop")


class TestControlRetropieServiceAsync:
    """Tests for the non-blocking wrapper."""

    @patch("services.retropie.subprocess.run")
    @pytest.mark.asyncio
    async def test_async_wrapper_runs_status(self, mock_run):
        """The async wrapper delegates the status action and returns its result."""
        mock_run.return_value = MagicMock(returncode=0, stdout="active\n", stderr="")

        assert await control_retropie_service_async("status") == "activo"
