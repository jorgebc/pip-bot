"""Controls the EmulationStation (RetroPie) systemd service."""

import subprocess

from utils.concurrency import run_blocking
from utils.logger import get_logger

logger = get_logger(__name__)

_RETROPIE_ACTIONS = frozenset({"start", "stop", "status"})
_COMMAND_TIMEOUT_SECONDS = 40


def control_retropie_service(action: str) -> str:
    """Run an allowlisted action against the retropie-es systemd service.

    Args:
        action: One of ``start``, ``stop`` or ``status``.

    Returns:
        For ``status``, ``"activo"`` or ``"parado"``. For other actions,
        the command's standard output.

    Raises:
        ValueError: If the action is not allowlisted.
        subprocess.CalledProcessError: If systemctl fails an operation.
        FileNotFoundError: If sudo or systemctl cannot be executed.
        subprocess.TimeoutExpired: If systemctl exceeds its timeout.
        RuntimeError: If ``is-active`` returns an unexpected or inconsistent state.
    """
    if action not in _RETROPIE_ACTIONS:
        raise ValueError(f"Unsupported RetroPie action: {action}")

    systemctl_action = "is-active" if action == "status" else action
    command = ["sudo", "/usr/bin/systemctl", systemctl_action, "retropie-es"]
    logger.info("Running EmulationStation systemd action: %s", action)

    try:
        if action == "status":
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                shell=False,
                timeout=_COMMAND_TIMEOUT_SECONDS,
            )
            state = result.stdout.strip()
            if state == "active" and result.returncode == 0:
                return "activo"
            if state == "inactive" and result.returncode != 0:
                return "parado"
            logger.error(
                "Unexpected systemctl is-active result (exit %s, state %r): %s",
                result.returncode,
                state,
                result.stderr,
            )
            raise RuntimeError("systemctl returned an unexpected EmulationStation service state")

        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            shell=False,
            timeout=_COMMAND_TIMEOUT_SECONDS,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as error:
        logger.error(
            "systemctl EmulationStation action %s failed (exit %s): %s",
            action,
            error.returncode,
            error.stderr,
        )
        raise
    except FileNotFoundError:
        logger.error(
            "Could not find sudo or /usr/bin/systemctl for EmulationStation action %s",
            action,
        )
        raise
    except subprocess.TimeoutExpired:
        logger.error("systemctl EmulationStation action %s timed out", action)
        raise
    except OSError as error:
        logger.error("Could not execute systemctl EmulationStation action %s: %s", action, error)
        raise


async def control_retropie_service_async(action: str) -> str:
    """Run a RetroPie systemd action without blocking the event loop.

    Args:
        action: One of ``start``, ``stop`` or ``status``.

    Returns:
        The result from :func:`control_retropie_service`.

    Raises:
        ValueError: If the action is not allowlisted.
        subprocess.CalledProcessError: If systemctl fails an operation.
        FileNotFoundError: If sudo or systemctl cannot be executed.
        subprocess.TimeoutExpired: If systemctl exceeds its timeout.
        RuntimeError: If ``is-active`` returns an unexpected or inconsistent state.
    """
    return await run_blocking(control_retropie_service, action)
