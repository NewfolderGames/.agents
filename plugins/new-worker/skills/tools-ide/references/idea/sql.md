# IntelliJ Database and SQL MCP Tools

Required parameters carry `*`. Always pass `projectPath`. Follow [../../SKILL.md](../../SKILL.md) and [idea.md](../idea.md).

> [!WARNING]
> Never ask for DB usernames or passwords in chat, never embed plaintext credentials in JDBC URLs, and never read or dump credential tables. Let the user enter credentials in the IDE UI.

## Connections and Schema Introspection
- `list_database_connections`: call first for exact `connectionId`/`name`; check `isDDL` and `readOnly` before querying or writing.
- `create_database_connection` (`dbms`*, `name`*, `needToCheckDs`*, `url`*) / `edit_database_connection` (`connectionId`*, `dbms`*, `needToCheckDs`*, `url`*) / `test_database_connection` (`id`*): never guess `localhost` or default ports; `edit_database_connection` cannot rename connections (pass `driverName` as `dbms` to keep driver, and stop after 2 failed tries without new user input).
- `list_database_schemas` (`connectionId`*): preserve exact `databaseName` (even `""`). If empty, call `test_database_connection` to tell connection failure from an empty DB.
- `introspect_schema` (`connectionId`*, `databaseName`*, `schemaName`*): call once per schema when `isIntrospected` is `false`.
- `list_schema_object_kinds` (`connectionId`*), `list_schema_objects` (`connectionId`*, `databaseName`*, `schemaName`*, `kind`), `get_database_object_description` (`connectionId`*, `databaseName`*, `kind`*, `objectName`*, `schemaName`*): returns empty `definitions` if missing or unintrospected.

## Queries and Execution Control
> [!CAUTION]
> Confirm with the user before `DROP`, `TRUNCATE`, bulk `DELETE`/`UPDATE` without `WHERE`, irreversible DDL/DML writes, or `import_data`.

- `preview_table_data` (`connectionId`*, `databaseName`*, `schemaName`*, `tableName`*, `maxRowCount` >= 1): quick CSV preview without SQL (requires introspected non-DDL connection).
- `execute_sql_query` (`connectionId`*, `databaseName`*, `queryText`*, `schemaName`*): runs one statement (10-row CSV cap; returns `resultSetId` or success string). Put major SQL clauses on separate lines.
- `execute_cross_db_query` (`queryText`*): DuckDB SQL joining connections via `dg_cross('<connection name>', '<read-only SQL>' [, search_path := '<db>.<schema>'])` with doubled single quotes `''`; push filters/limits inside `<query>`.
- `fetch_query_result` (`offset`*, `resultSetId`*), `list_recent_sql_queries` (`connectionId`*), `cancel_sql_query` (`sessionId`*): `offset` is 0-based.

## Export and Import Payloads
- `list_data_extractors` -> `export_query_result` (`exportConfig`*, `extractorName`*, `fileName`*, `resultSetId`*, `preview`): omit extension from `fileName`; run `preview: true` first; confirm before exporting sensitive rows. Pass all 8 schema-required keys in `exportConfig`:
  ```json
  {
    "excludedColumnIndices": [0, 3],
    "addColumnHeader": true,
    "addRowHeader": false,
    "addTableDdl": false,
    "isTransposed": false,
    "addComputedColumns": false,
    "addGeneratedColumns": false,
    "addQuery": false
  }
  ```
- `inspect_import_file` (`source`*, `sampleRowLimit`) / `inspect_import_query` (`resultSetId`*, `sampleRowLimit`): `source.filePath` must be absolute; set `firstColumnIsHeader: null` for scripted loaders (JSON, XLS, XLSX, Parquet); reuse returned repaired `resultSet.columns[].name`. When passing `csvFormat`, include all 5 required keys (`valueSeparator`, `recordSeparator`, `quote`, `nullText`, `trimWhitespace`):
  ```json
  {
    "filePath": "/abs/path/to/users.csv",
    "charset": "UTF-8",
    "firstRowIsHeader": true,
    "firstColumnIsHeader": null,
    "csvFormat": {
      "valueSeparator": ",",
      "recordSeparator": "\n",
      "quote": "\"",
      "quoteEscape": null,
      "nullText": "",
      "trimWhitespace": false
    }
  }
  ```
- `import_data` (`columnMappings`*, `resultSetId`*, `target`*, `excludedSourceColumns`, `options`): imports into an existing table (no DDL; prompts for `WRITE_DATA` consent after pre-validating `BLOCKER` mismatches). Omit a target column to keep its DB default. Include both required keys when passing `options`:
  ```json
  {
    "resultSetId": "<id>",
    "target": {
      "connectionId": "<connectionId>",
      "databaseName": "<databaseName>",
      "schemaName": "<schemaName>",
      "tableName": "<existingTableName>"
    },
    "columnMappings": [
      { "sourceColumn": "email", "targetColumn": "email", "inferredTargetType": null, "mismatch": null }
    ],
    "excludedSourceColumns": ["internal_note"],
    "options": {
      "insertInconvertibleAsNull": false,
      "disableConstraintsAndLockTable": false
    }
  }
  ```
