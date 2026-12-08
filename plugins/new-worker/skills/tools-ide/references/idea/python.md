# IntelliJ PyCharm Python MCP Tools

Required parameters carry `*`. Always pass `projectPath`. Use these in unfamiliar Python modules so commands use the IDE-configured environment instead of system Python.

1. Call `get_python_environment` (`filePath`*) to get the interpreter path, environment type (`venv`, `conda`, `system`), and package manager (`uv`, `poetry`, `pip`, `conda`).
2. Only if `noInterpreterConfigured` is non-null, call `configure_python_interpreter` (`filePath`*): detects `.venv`, `uv`, `poetry`, `hatch`, or `pipenv` (does not install missing tools).
3. If configuration fails because a tool (`uv`, `poetry`) is missing, report it instead of silently falling back to system Python.
4. Once you have the interpreter path, run tests, linters, and scripts directly through your built-in shell tool.
