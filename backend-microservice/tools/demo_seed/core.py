"""Manifest-driven additive data seeding through the repository's local MySQL Docker."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4

from sql import SeedError, SeedRow, ident, literal, read_source

BACKEND = Path(__file__).resolve().parents[2]
DATASETS = BACKEND / "tools/demo_seed/datasets"


def local_directory():
    root = os.environ.get("LOCALAPPDATA")
    if not root:
        raise SeedError("LOCALAPPDATA is required for the Windows local demo runtime")
    path = Path(root) / "MarketplaceDemo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def run(command, *, data=None, env=None, timeout=180, stdout=None, stderr=None):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    result = subprocess.run(command, input=data, text=True, encoding="utf-8", env=env,
                            stdout=stdout or subprocess.PIPE, stderr=stderr or subprocess.PIPE,
                            timeout=timeout, **options)
    if result.returncode:
        # SQL, connection details and credentials never appear in a CLI error.
        code = re.search(r"ERROR (\d+)", result.stderr or "")
        suffix = " MySQL code " + code[1] if code else ""
        raise SeedError("Command failed: " + Path(str(command[0])).name + suffix)
    return result.stdout or ""


class DockerMysql:
    def __init__(self, container=None, *, port=3307, password=None):
        self.container = container
        self.port = port
        self._password = password

    def prefix(self):
        return (["docker", "exec", "-i", self.container] if self.container else
                ["docker", "compose", "-f", str(BACKEND / "docker-compose.yml"), "exec", "-T", "mysql"])

    def execute(self, sql):
        return run(self.prefix() + ["sh", "-c",
            'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql -uroot --batch --raw --skip-column-names --default-character-set=utf8mb4'], data=sql)

    def root_password(self):
        return self._password or run(self.prefix() + ["printenv", "MYSQL_ROOT_PASSWORD"]).strip()

    def migration_environment(self):
        return {"CHATBOT_DB_HOST": "127.0.0.1", "CHATBOT_DB_PORT": str(self.port),
                "CHATBOT_DB_USER": "root", "CHATBOT_DB_PASSWORD": self.root_password()}

    def query(self, sql):
        if not re.match(r"\s*(SELECT|SHOW)\b", sql, re.I):
            raise SeedError("Read-only query expected")
        return [json.loads(line) for line in self.execute(sql).splitlines() if line]

    def columns(self, schema):
        rows = self.query("SELECT JSON_OBJECT('table',TABLE_NAME,'name',COLUMN_NAME,'nullable',IS_NULLABLE,"
            "'default',COLUMN_DEFAULT,'extra',EXTRA,'type',COLUMN_TYPE,'collation',COLLATION_NAME,"
            "'charset',CHARACTER_SET_NAME) FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=" + literal(schema) + " ORDER BY TABLE_NAME,ORDINAL_POSITION;")
        result = {}
        for row in rows:
            result.setdefault(row["table"], {})[row["name"]] = row
        return result

    def schemas(self):
        return self.query("SELECT JSON_QUOTE(SCHEMA_NAME) FROM information_schema.SCHEMATA;")

    def backup(self, schemas, destination=None):
        existing = sorted(set(schemas) & set(self.schemas()))
        if not existing:
            return None
        directory = destination or local_directory() / "backups" / (
            datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8])
        directory.mkdir(parents=True, exist_ok=False)
        target = directory / "before-seed.sql"
        # Identifiers are validated before being interpolated into the fixed shell command.
        for schema in existing:
            ident(schema)
        command = self.prefix() + ["sh", "-c",
            'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysqldump -uroot --single-transaction --routines --triggers --databases '
            + " ".join(existing)]
        with target.open("w", encoding="utf-8", newline="\n") as output:
            run(command, stdout=output)
        return target


@dataclass
class Dataset:
    name: str
    directory: Path
    config: dict

    @property
    def schema(self):
        return self.config.get("database")

    def source(self, value):
        path = (BACKEND / value).resolve()
        if not path.is_relative_to(BACKEND.resolve()) or not path.is_file():
            raise SeedError(self.name + ": source must be an existing file inside backend-microservice")
        return path


def discover(directory=DATASETS):
    datasets = {}
    for path in sorted(directory.glob("*/manifest.json")):
        config = json.loads(path.read_text(encoding="utf-8"))
        name = config.get("service", "")
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name) or name in datasets:
            raise SeedError("Invalid or duplicate service manifest")
        if config.get("version") != 1:
            raise SeedError(name + ": unsupported manifest format")
        schema = config.get("database")
        if schema is not None and not re.fullmatch(r"ecommerce_[a-z0-9_]+", schema):
            raise SeedError(name + ": invalid database name")
        datasets[name] = Dataset(name, path.parent, config)
    if not datasets:
        raise SeedError("No seed manifests found")
    return datasets


def ordered(datasets, selected=None):
    result, visiting, visited = [], set(), set()
    def visit(name):
        if name not in datasets:
            raise SeedError("Unknown service or dependency: " + name)
        if name in visiting:
            raise SeedError("Cycle in seed dependencies: " + name)
        if name in visited:
            return
        visiting.add(name)
        for dependency in datasets[name].config.get("depends_on", []):
            visit(dependency)
        visiting.remove(name)
        visited.add(name)
        result.append(datasets[name])
    for name in selected or sorted(datasets):
        visit(name)
    return result


def dataset_rows(dataset, now=None):
    now = now or int(time.time() * 1000)
    if dataset.config.get("records"):
        records = json.loads(dataset.source(dataset.config["records"]).read_text(encoding="utf-8"))
        result = []
        for record in records:
            values = {}
            for name, value in record["values"].items():
                if isinstance(value, dict):
                    if set(value) != {"relative_ms"} or type(value["relative_ms"]) is not int:
                        raise SeedError("Unsupported record expression")
                    value = now + value["relative_ms"]
                values[name] = literal(value)
            if "input_digest" in values and values["input_digest"] == "'AUTO'":
                source = record["digest_text"]
                values["input_digest"] = literal(hashlib.sha256(source.encode()).hexdigest())
            result.append(SeedRow(record["table"], values))
        return result, [], []
    source = dataset.config.get("source")
    if not source:
        return [], [], []
    return read_source(dataset.source(source).read_text(encoding="utf-8-sig"), dataset.schema,
                       dataset.config.get("scoped_source", False))


def compile_dataset(dataset, metadata, now=None):
    rows, settings, _ = dataset_rows(dataset, now)
    statements, counts = ["USE " + ident(dataset.schema)] if rows else [], {}
    statements.extend(settings)
    for row in rows:
        table = row.table
        columns = metadata.get(table)
        if columns is None:
            raise SeedError(dataset.name + "." + table + ": table missing, run its migration first")
        values = dict(row.values)
        for name, value in dataset.config.get("defaults", {}).get(table, {}).items():
            if name not in values:
                values[name] = literal(value)
        unknown = set(values) - set(columns)
        if unknown:
            raise SeedError(dataset.name + "." + table + ": missing schema columns " + ", ".join(sorted(unknown)))
        missing = [name for name, info in columns.items() if name not in values
                   and info["nullable"] == "NO" and info["default"] is None
                   and "auto_increment" not in info["extra"].lower() and "generated" not in info["extra"].lower()]
        if missing:
            raise SeedError(dataset.name + "." + table + ": required seed values missing "
                            + ", ".join(missing) + "; add explicit manifest defaults or seed fields")
        keys = dataset.config.get("natural_keys", {}).get(table)
        if keys is None:
            keys = ["id"] if "id" in values and "UUID(" not in values["id"].upper() else None
        if not keys or any(key not in values for key in keys):
            raise SeedError(dataset.name + "." + table + ": declare stable natural_keys for generated IDs")
        patches = dataset.config.get("patch_columns", {}).get(table, [])
        if any(key not in values or key in keys for key in patches):
            raise SeedError(dataset.name + "." + table + ": invalid patch_columns")
        names = list(values)
        head = "INSERT INTO " + ident(table) + " (" + ",".join(map(ident, names)) + ") "
        if patches:
            # Explicit opt-in. Stable seed IDs constrain which existing rows can change.
            if keys != ["id"]:
                raise SeedError("patch_columns requires a stable id")
            statement = head + "VALUES (" + ",".join(values.values()) + ") ON DUPLICATE KEY UPDATE "
            statement += ",".join(ident(key) + "=CASE WHEN `id`=VALUES(`id`) THEN VALUES("
                                  + ident(key) + ") ELSE " + ident(key) + " END" for key in patches)
        else:
            comparisons = []
            for key in keys:
                operand = values[key]
                collation = columns[key].get("collation")
                if collation:
                    charset = columns[key]["charset"]
                    ident(collation)
                    ident(charset)
                    operand = "CONVERT(" + operand + " USING " + charset + ") COLLATE " + collation
                comparisons.append(ident(key) + " <=> " + operand)
            predicate = " AND ".join(comparisons)
            noop = keys[0]
            statement = head + "SELECT " + ",".join(values.values()) + " FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM "
            statement += ident(table) + " WHERE " + predicate + ") ON DUPLICATE KEY UPDATE " + ident(noop) + "=" + ident(noop)
        statements.append(statement)
        counts[table] = counts.get(table, 0) + 1
    return statements, counts


def build_plan(database, datasets):
    statements, report = [], []
    # Compile every selected dataset before performing any writes.
    for dataset in datasets:
        metadata = database.columns(dataset.schema) if dataset.schema else {}
        sql, counts = compile_dataset(dataset, metadata)
        statements.extend(sql)
        report.append({"service": dataset.name, "database": dataset.schema, "seed_rows": counts,
                       "patch_columns": dataset.config.get("patch_columns", {})})
    return statements, report


def apply(database, datasets, backup_directory=None):
    statements, report = build_plan(database, datasets)
    backup = database.backup([d.schema for d in datasets if d.schema], backup_directory)
    schemas = [dataset.schema for dataset in datasets if dataset.schema]
    if not schemas:
        return report, backup
    guard = ("USE " + ident(schemas[0]) + ";\n"
             "CREATE TEMPORARY TABLE demo_seed_guard (held INT NOT NULL CHECK (held=1));\n"
             "INSERT INTO demo_seed_guard VALUES (GET_LOCK('marketplace.demo.seed',10));\n")
    database.execute(guard + "START TRANSACTION;\n" + ";\n".join(statements) + ";\nCOMMIT;\n")
    return report, backup


def verify(database, datasets):
    results = []
    for dataset in datasets:
        for check in dataset.config.get("checks", []):
            table = check["table"]
            count = database.query("SELECT COUNT(*) FROM " + ident(dataset.schema) + "." + ident(table) + ";")[0]
            if count < check.get("min", 1):
                raise SeedError(dataset.name + "." + table + ": expected at least " + str(check.get("min", 1)))
            results.append({"service": dataset.name, "table": table, "rows": count})
        for value in dataset.config.get("verify_sql", []):
            source = dataset.source(value).read_text(encoding="utf-8-sig")
            for statement in read_verify(source):
                output = database.execute("USE " + ident(dataset.schema) + ";\n" + statement + ";\n")
                for line in output.splitlines():
                    if "_violations\t" in line and int(line.rsplit("\t", 1)[1]) != 0:
                        raise SeedError(dataset.name + ": seed invariant failed")
    return results


def read_verify(source):
    from sql import split_sql
    statements = split_sql(source)
    if any(not re.match(r"SELECT\b", s, re.I) for s in statements):
        raise SeedError("verify_sql must contain SELECT statements only")
    return statements
