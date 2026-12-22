"""Run Android platform tools and normalize command failures."""

import subprocess


class DeviceReportError(RuntimeError):
  """The ADB connection or device report could not be collected."""


def run_tool(
  command: list[str], arguments: list[str], timeout: float, *, tool: str = "ADB", script: bytes | None = None,
) -> tuple[str, str]:
  """Run a platform tool with a time limit and return both output streams."""
  try:
    result = subprocess.run(
      [*command, *arguments],
      input=script,
      stdin=subprocess.DEVNULL if script is None else None,
      capture_output=True,
      timeout=timeout,
      check=False,
    )
  except FileNotFoundError as error:
    raise DeviceReportError(f"{tool} wurde nicht gefunden ({command[0]}).") from error
  except subprocess.TimeoutExpired as error:
    raise DeviceReportError(f"{tool} hat nach {timeout:g} Sekunden nicht geantwortet.") from error

  stdout = result.stdout.decode("utf-8", errors="replace")
  stderr = result.stderr.decode("utf-8", errors="replace")
  if result.returncode:
    detail = stderr.strip() or stdout.strip() or f"Exitcode {result.returncode}"
    raise DeviceReportError(f"{tool}-Befehl fehlgeschlagen: {detail}")
  return stdout, stderr
