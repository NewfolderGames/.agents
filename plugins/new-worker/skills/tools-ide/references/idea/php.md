# IntelliJ PhpStorm MCP Tools

Required parameters carry `*`. Always pass `projectPath`. Interactive PHP debugging uses cross-language `xdebug_*` in [idea.md](../idea.md).

- `get_php_project_config`: reads PHP language level, interpreter metadata (local, Docker, SSH), version, extensions, `php.ini`, and active debuggers without disk or network calls.
- `get_composer_dependencies` (`nameFilter`): lists installed packages from indexed `composer.lock` across monorepo sub-projects with optional case-insensitive glob `nameFilter`.
- `get_structural_patterns` (`category` [`General`, `Expressions`, `Suspicious`]): call before `search_structural` with `fileType: "PHP"` (`$a$->$b$()`, `new $Class$()`, `class $a$ extends $b$ {}`). Note that PHP SSR can miss modifiers like `readonly` and complex nested constraints behave less consistently than Java SSR.
