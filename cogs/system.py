"""System commands: /ping, /status, /help, /temp, /reboot, /kodi, /retropie."""

import asyncio
import subprocess

import discord
from discord import app_commands
from discord.ext import commands

from cogs._views import RebootConfirmView
from config import get_settings
from services.kodi import control_kodi_service_async
from services.retropie import control_retropie_service_async
from services.system import (
    get_cpu_temperature_async,
    get_journal_logs_async,
    get_system_status_async,
    reboot_system_async,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class SystemCog(commands.Cog):
    """System monitoring commands for Discord."""

    def __init__(self, bot: commands.Bot) -> None:
        """Initialize the SystemCog with bot instance."""
        self.bot = bot

    @app_commands.command(name="ping", description="Check bot latency and status")
    @app_commands.checks.cooldown(1, 60)
    async def ping(self, interaction: discord.Interaction) -> None:
        """
        Respond with 'Pong!' and current bot latency.

        Args:
            interaction: Discord interaction object.
        """
        try:
            async with asyncio.timeout(5):
                latency_ms = round(self.bot.latency * 1000)
                await interaction.response.send_message(
                    f"Pong! Latency: {latency_ms}ms",
                    ephemeral=True,
                )
                logger.debug(f"Responded to /ping command (latency: {latency_ms}ms)")
        except TimeoutError:
            logger.error("Timeout sending /ping response")
            try:
                await interaction.response.send_message(
                    "❌ Request timed out",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send timeout error: {e}")
        except Exception as e:
            logger.error(f"Error in /ping command: {e}", exc_info=True)
            try:
                await interaction.response.send_message(
                    f"❌ Error: {str(e)}",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}")

    @app_commands.command(
        name="status", description="Get system health metrics (CPU, RAM, disk, uptime)"
    )
    @app_commands.checks.cooldown(1, 60)
    async def status(self, interaction: discord.Interaction) -> None:
        """
        Display system health metrics for the Raspberry Pi.

        Metrics include CPU usage, RAM usage, disk usage, and uptime.

        Args:
            interaction: Discord interaction object.
        """
        try:
            # Defer the response since metric collection may take a moment
            async with asyncio.timeout(15):
                await interaction.response.defer(ephemeral=True)

                # Collect system metrics asynchronously (non-blocking)
                status = await get_system_status_async()

                # Format response as an embed for better readability
                embed = discord.Embed(
                    title="System Status",
                    description="Current health metrics for the Raspberry Pi",
                    color=discord.Color.green(),
                )

                embed.add_field(
                    name="⏱️ Uptime",
                    value=status.uptime,
                    inline=False,
                )

                embed.add_field(
                    name="💻 CPU",
                    value=f"{status.cpu_percent:.1f}%",
                    inline=True,
                )

                embed.add_field(
                    name="🧠 RAM",
                    value=(
                        f"{status.ram_percent:.1f}% "
                        f"({status.ram_used_gb:.1f} / {status.ram_total_gb:.1f} GB)"
                    ),
                    inline=True,
                )

                embed.add_field(
                    name="💾 Disk",
                    value=(
                        f"{status.disk_percent:.1f}% "
                        f"({status.disk_used_gb:.1f} / {status.disk_total_gb:.1f} GB)"
                    ),
                    inline=True,
                )

                await interaction.followup.send(embed=embed, ephemeral=True)
                logger.debug("Responded to /status command")

        except TimeoutError:
            logger.error("Timeout collecting system status")
            # Only try to respond if we haven't already deferred
            try:
                # Check if response was already deferred
                if not interaction.response.is_done():
                    await interaction.response.defer(ephemeral=True)
                await interaction.followup.send(
                    "❌ Request timed out (took longer than 15 seconds)",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send timeout error: {e}")

        except Exception as e:
            logger.error(f"Error in /status command: {e}", exc_info=True)
            try:
                # Try to defer if not already done
                if not interaction.response.is_done():
                    await interaction.response.defer(ephemeral=True)
                await interaction.followup.send(
                    f"❌ Error retrieving system status: {str(e)}",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}", exc_info=True)

    @app_commands.command(name="temp", description="Show current CPU temperature")
    @app_commands.checks.cooldown(1, 30)
    async def temp(self, interaction: discord.Interaction) -> None:
        """
        Display the current CPU temperature of the Raspberry Pi.

        Reads the temperature from the Linux thermal subsystem and shows it
        with a color-coded embed (green below 70°C, red at 70°C or above).

        Args:
            interaction: Discord interaction object.
        """
        try:
            async with asyncio.timeout(10):
                temp_c = await get_cpu_temperature_async()

                color = discord.Color.red() if temp_c >= 70.0 else discord.Color.green()
                status_label = "Hot" if temp_c >= 70.0 else "Normal"

                embed = discord.Embed(
                    title="CPU Temperature",
                    color=color,
                )
                embed.add_field(
                    name="🌡️ Temperature",
                    value=f"{temp_c:.1f}°C — {status_label}",
                    inline=False,
                )

                await interaction.response.send_message(embed=embed, ephemeral=True)
                logger.debug(f"Responded to /temp command ({temp_c:.1f}°C)")

        except FileNotFoundError:
            logger.error("Thermal zone file not found — not running on Linux/RPi?")
            try:
                await interaction.response.send_message(
                    "❌ CPU temperature is not available on this system.",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send error response: {e}")

        except TimeoutError:
            logger.error("Timeout reading CPU temperature")
            try:
                await interaction.response.send_message(
                    "❌ Request timed out",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send timeout error: {e}")

        except Exception as e:
            logger.error(f"Error in /temp command: {e}", exc_info=True)
            try:
                await interaction.response.send_message(
                    f"❌ Error reading CPU temperature: {str(e)}",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}")

    @app_commands.command(name="reboot", description="Reboot the Raspberry Pi (confirm required)")
    @app_commands.checks.cooldown(1, 300)
    async def reboot(self, interaction: discord.Interaction) -> None:
        """
        Reboot the Raspberry Pi after an explicit confirmation step.

        Sends an ephemeral message with Confirm and Cancel buttons. The reboot
        only proceeds when the user presses Confirm within 30 seconds.

        Args:
            interaction: Discord interaction object.
        """
        view = RebootConfirmView()
        await interaction.response.send_message(
            "⚠️ Are you sure you want to reboot the Raspberry Pi?",
            view=view,
            ephemeral=True,
        )
        await view.wait()

        if view.confirmed is None:
            # Timed out — edit the original message
            try:
                await interaction.edit_original_response(
                    content="⏱️ Reboot cancelled — confirmation timed out.",
                    view=None,
                )
            except discord.HTTPException as e:
                logger.error(f"Failed to edit timeout message: {e}")
            return

        if not view.confirmed:
            try:
                await interaction.edit_original_response(
                    content="✅ Reboot cancelled.",
                    view=None,
                )
            except discord.HTTPException as e:
                logger.error(f"Failed to edit cancel message: {e}")
            return

        # User confirmed — notify and reboot
        try:
            await interaction.edit_original_response(
                content="🔄 Rebooting the Raspberry Pi now…",
                view=None,
            )
        except discord.HTTPException as e:
            logger.error(f"Failed to send reboot confirmation message: {e}")

        try:
            await reboot_system_async()
        except subprocess.CalledProcessError as e:
            logger.error(f"Reboot command failed: {e}")
            try:
                await interaction.edit_original_response(
                    content=f"❌ Reboot failed: command exited with code {e.returncode}.",
                    view=None,
                )
            except discord.HTTPException as followup_error:
                logger.error(f"Failed to send reboot error response: {followup_error}")
        except OSError as e:
            logger.error(f"Reboot OS error: {e}", exc_info=True)
            try:
                await interaction.edit_original_response(
                    content="❌ Reboot failed: could not execute reboot command.",
                    view=None,
                )
            except discord.HTTPException as followup_error:
                logger.error(f"Failed to send reboot error response: {followup_error}")

    @app_commands.command(
        name="logs", description="Show the last N lines from the bot journal (default 20, max 50)"
    )
    @app_commands.describe(lines="Number of log lines to retrieve (1–50, default 20)")
    @app_commands.checks.cooldown(1, 30)
    async def logs(self, interaction: discord.Interaction, lines: int = 20) -> None:
        """
        Display the last N lines from the bot's systemd journal.

        Runs ``journalctl -u pip-bot`` on the host and returns the output in a
        code block. Useful for remote diagnosis without SSH access.

        Args:
            interaction: Discord interaction object.
            lines: Number of log lines to retrieve (clamped to 1–50).
        """
        # Clamp here so the description shown to users is always accurate
        lines = max(1, min(lines, 50))
        try:
            async with asyncio.timeout(15):
                await interaction.response.defer(ephemeral=True)
                output = await get_journal_logs_async(lines)

                if not output.strip():
                    await interaction.followup.send("No log output returned.", ephemeral=True)
                    return

                # Discord message limit is 2000 characters.
                # Account for code-block delimiters (8 chars) AND the truncation
                # prefix (37 chars) so the final message never exceeds 2000.
                _TRUNCATION_PREFIX = "*(output truncated — showing tail)*\n"
                _CODE_BLOCK_OVERHEAD = 8  # len("```\n") + len("\n```")
                _MAX_MSG = 2000

                truncated = False
                if len(output) > _MAX_MSG - _CODE_BLOCK_OVERHEAD:
                    max_content = _MAX_MSG - _CODE_BLOCK_OVERHEAD - len(_TRUNCATION_PREFIX)
                    output = output[-max_content:]
                    truncated = True

                message = f"```\n{output}\n```"
                if truncated:
                    message = _TRUNCATION_PREFIX + message

                await interaction.followup.send(message, ephemeral=True)
                logger.debug(f"Responded to /logs command ({lines} lines)")

        except FileNotFoundError:
            logger.error("journalctl not found — not running on a systemd system?")
            try:
                await interaction.followup.send(
                    "❌ `journalctl` is not available on this system.",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send error response: {e}")

        except subprocess.CalledProcessError as e:
            logger.error(f"journalctl failed with exit code {e.returncode}")
            try:
                await interaction.followup.send(
                    f"❌ Journal read failed (exit code {e.returncode}).",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}")

        except TimeoutError:
            logger.error("Timeout reading journal logs")
            try:
                await interaction.followup.send(
                    "❌ Request timed out reading journal logs.",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send timeout error: {e}")

        except Exception as e:
            logger.error(f"Error in /logs command: {e}", exc_info=True)
            try:
                await interaction.followup.send(
                    f"❌ Error retrieving logs: {str(e)}",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}")

    @app_commands.command(name="kodi", description="Control the Kodi systemd service")
    @app_commands.describe(action="Action to perform on Kodi")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="start", value="start"),
            app_commands.Choice(name="stop", value="stop"),
            app_commands.Choice(name="restart", value="restart"),
            app_commands.Choice(name="status", value="status"),
        ]
    )
    @app_commands.checks.cooldown(1, 30)
    async def kodi(self, interaction: discord.Interaction, action: str) -> None:
        """Control Kodi after checking the invoking user's allowlist membership.

        Args:
            interaction: Discord interaction object.
            action: One of ``start``, ``stop``, ``restart``, or ``status``.
        """
        allowed_user_ids = get_settings().allowed_agent_ids
        if interaction.user.id not in allowed_user_ids:
            logger.warning("User %s was denied access to /kodi", interaction.user.id)
            await interaction.response.send_message(
                "❌ No tienes permiso para usar este comando.",
                ephemeral=True,
            )
            return

        try:
            await interaction.response.defer(ephemeral=True)
            result = await control_kodi_service_async(action)
            if action == "status":
                message = f"Estado de Kodi: {result}."
            else:
                action_messages = {
                    "start": "Kodi iniciado correctamente.",
                    "stop": "Kodi detenido correctamente.",
                    "restart": "Kodi reiniciado correctamente.",
                }
                message = action_messages[action]
            await interaction.followup.send(message, ephemeral=True)
            logger.info("Responded to /kodi %s", action)
        except ValueError:
            logger.warning("Rejected invalid /kodi action: %s", action)
            await interaction.followup.send(
                "❌ Acción de Kodi no válida.",
                ephemeral=True,
            )
        except subprocess.CalledProcessError as error:
            logger.error("systemctl failed for /kodi %s (exit %s)", action, error.returncode)
            await interaction.followup.send(
                f"❌ No se pudo ejecutar la acción de Kodi (código {error.returncode}).",
                ephemeral=True,
            )
        except FileNotFoundError:
            logger.error("sudo or /usr/bin/systemctl not found for /kodi")
            await interaction.followup.send(
                "❌ No se pudo encontrar `sudo` o `/usr/bin/systemctl`.",
                ephemeral=True,
            )
        except subprocess.TimeoutExpired:
            logger.error("Timeout executing /kodi %s", action)
            await interaction.followup.send(
                "❌ La operación de Kodi superó el tiempo límite.",
                ephemeral=True,
            )
        except RuntimeError:
            logger.error("Unexpected systemctl status returned for /kodi")
            await interaction.followup.send(
                "❌ systemctl devolvió un estado inesperado para Kodi.",
                ephemeral=True,
            )
        except OSError as error:
            logger.error("Could not execute /kodi %s: %s", action, error, exc_info=True)
            await interaction.followup.send(
                "❌ No se pudo ejecutar el comando de systemd.",
                ephemeral=True,
            )

    @app_commands.command(
        name="retropie",
        description="Control the EmulationStation (RetroPie) systemd service",
    )
    @app_commands.describe(action="Action to perform on EmulationStation")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="start", value="start"),
            app_commands.Choice(name="stop", value="stop"),
            app_commands.Choice(name="status", value="status"),
        ]
    )
    @app_commands.checks.cooldown(1, 30)
    async def retropie(self, interaction: discord.Interaction, action: str) -> None:
        """Control EmulationStation after checking the invoking user's allowlist membership.

        Args:
            interaction: Discord interaction object.
            action: One of ``start``, ``stop`` or ``status``.
        """
        allowed_user_ids = get_settings().allowed_agent_ids
        if interaction.user.id not in allowed_user_ids:
            logger.warning(
                "User %s was denied access to /retropie",
                interaction.user.id,
            )
            await interaction.response.send_message(
                "❌ No tienes permiso para usar este comando.",
                ephemeral=True,
            )
            return

        try:
            await interaction.response.defer(ephemeral=True)
            result = await control_retropie_service_async(action)
            if action == "status":
                message = f"Estado de EmulationStation: {result}."
            elif action == "start":
                message = "EmulationStation iniciado correctamente."
            else:
                message = (
                    "EmulationStation detenido. Los procesos y el juego abierto se cerraron "
                    "sin garantizar que se haya guardado la partida."
                )
            await interaction.followup.send(message, ephemeral=True)
            logger.info("Responded to /retropie %s", action)
        except ValueError:
            logger.warning("Rejected invalid /retropie action: %s", action)
            await interaction.followup.send(
                "❌ Acción de EmulationStation no válida.",
                ephemeral=True,
            )
        except subprocess.CalledProcessError as error:
            logger.error(
                "systemctl failed for /retropie %s (exit %s)",
                action,
                error.returncode,
            )
            await interaction.followup.send(
                f"❌ No se pudo ejecutar la acción de EmulationStation "
                f"(código {error.returncode}).",
                ephemeral=True,
            )
        except FileNotFoundError:
            logger.error("sudo or /usr/bin/systemctl not found for /retropie")
            await interaction.followup.send(
                "❌ No se pudo encontrar `sudo` o `/usr/bin/systemctl`.",
                ephemeral=True,
            )
        except subprocess.TimeoutExpired:
            logger.error("Timeout executing /retropie %s", action)
            await interaction.followup.send(
                "❌ La operación de EmulationStation superó el tiempo límite.",
                ephemeral=True,
            )
        except RuntimeError:
            logger.error("Unexpected systemctl status returned for /retropie")
            await interaction.followup.send(
                "❌ systemctl devolvió un estado inesperado para EmulationStation.",
                ephemeral=True,
            )
        except OSError as error:
            logger.error("Could not execute /retropie %s: %s", action, error, exc_info=True)
            await interaction.followup.send(
                "❌ No se pudo ejecutar el comando de systemd.",
                ephemeral=True,
            )

    @app_commands.command(name="help", description="Show all available commands")
    @app_commands.checks.cooldown(1, 60)
    async def help(self, interaction: discord.Interaction) -> None:
        """
        Display a comprehensive list of all available bot commands.

        Shows all slash commands with their descriptions in a formatted embed.

        Args:
            interaction: Discord interaction object.
        """
        try:
            async with asyncio.timeout(10):
                # Create embed for command listing
                embed = discord.Embed(
                    title="📚 Bot Commands",
                    description="All available commands:",
                    color=discord.Color.blue(),
                )

                # Collect commands by iterating through all cogs
                cogs_with_commands = {}

                for cog_name, cog in self.bot.cogs.items():
                    cog_commands = cog.get_app_commands()
                    if cog_commands:
                        cogs_with_commands[cog_name] = cog_commands

                # GroupCog subcommands don't appear in get_app_commands() — discover
                # app_commands.Group entries directly from the bot's command tree.
                for tree_cmd in self.bot.tree.get_commands():
                    if isinstance(tree_cmd, app_commands.Group):
                        section = tree_cmd.name.capitalize()
                        if section not in cogs_with_commands:
                            cogs_with_commands[section] = [tree_cmd]

                # Format commands by cog
                if cogs_with_commands:
                    for cog_name, cog_commands in cogs_with_commands.items():
                        command_lines = []
                        for cmd in cog_commands:
                            if isinstance(cmd, app_commands.Group):
                                # Expand group subcommands as /group subcommand
                                for subcmd in cmd.commands:
                                    description = subcmd.description or "No description available"
                                    if len(description) > 80:
                                        description = description[:77] + "..."
                                    command_lines.append(
                                        f"`/{cmd.name} {subcmd.name}` — {description}"
                                    )
                            else:
                                description = cmd.description or "No description available"
                                # Truncate long descriptions at 80 chars
                                if len(description) > 80:
                                    description = description[:77] + "..."
                                command_lines.append(f"`/{cmd.name}` — {description}")

                        if command_lines:
                            embed.add_field(
                                name=cog_name,
                                value="\n".join(command_lines),
                                inline=False,
                            )
                else:
                    # Fallback: show basic built-in commands
                    embed.add_field(
                        name="System",
                        value=(
                            "`/ping` — Check bot latency and status\n"
                            "`/status` — Get system health metrics (CPU, RAM, disk, uptime)\n"
                            "`/help` — Show all available commands"
                        ),
                        inline=False,
                    )

                await interaction.response.send_message(embed=embed, ephemeral=True)
                logger.debug("Responded to /help command")

        except TimeoutError:
            logger.error("Timeout in /help command")
            try:
                await interaction.response.send_message(
                    "❌ Request timed out",
                    ephemeral=True,
                )
            except Exception as e:
                logger.error(f"Failed to send timeout error: {e}")

        except Exception as e:
            logger.error(f"Error in /help command: {e}", exc_info=True)
            try:
                await interaction.response.send_message(
                    f"❌ Error retrieving help: {str(e)}",
                    ephemeral=True,
                )
            except Exception as followup_error:
                logger.error(f"Failed to send error response: {followup_error}", exc_info=True)


async def setup(bot: commands.Bot) -> None:
    """Load the SystemCog into the bot.

    Args:
        bot: The Discord bot instance.
    """
    await bot.add_cog(SystemCog(bot))
    logger.debug("SystemCog loaded")
