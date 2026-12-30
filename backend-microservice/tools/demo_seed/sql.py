"""Restricted seed SQL reader. Existing seed files remain the source of demo values."""

from dataclasses import dataclass
import re


class SeedError(ValueError):
    pass


def ident(value):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", value):
        raise SeedError("Invalid SQL identifier")
    return "`" + value + "`"


def literal(value):
    if value is None:
        return "NULL"
    if type(value) is bool:
        return "1" if value else "0"
    if type(value) is int:
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"
    raise SeedError("Use integer, string, boolean or null seed values")


def split_sql(source, delimiter=";", nested=False):
    result, buffer, quote, depth, index = [], [], None, 0, 0
    while index < len(source):
        char = source[index]
        if quote:
            buffer.append(char)
            if char == "\\" and quote != "`" and index + 1 < len(source):
                index += 1
                buffer.append(source[index])
            elif char == quote:
                if index + 1 < len(source) and source[index + 1] == quote:
                    index += 1
                    buffer.append(source[index])
                else:
                    quote = None
        elif char in ("'", '"', "`"):
            quote = char
            buffer.append(char)
        elif source[index:index + 2] == "--" and (index + 2 == len(source) or source[index + 2].isspace()):
            end = source.find("\n", index)
            if end < 0:
                break
            index = end
            buffer.append("\n")
        elif source[index:index + 2] == "/*":
            if source[index:index + 3] == "/*!":
                raise SeedError("Executable SQL comments are not allowed in seed sources")
            end = source.find("*/", index + 2)
            if end < 0:
                raise SeedError("Unclosed SQL comment")
            index = end + 1
        elif nested and char == "(":
            depth += 1
            buffer.append(char)
        elif nested and char == ")":
            depth -= 1
            if depth < 0:
                raise SeedError("Unbalanced seed SQL")
            buffer.append(char)
        elif char == delimiter and depth == 0:
            value = "".join(buffer).strip()
            if value:
                result.append(value)
            buffer = []
        else:
            buffer.append(char)
        index += 1
    if quote or depth:
        raise SeedError("Unclosed SQL quote or parentheses")
    value = "".join(buffer).strip()
    if value:
        result.append(value)
    return result


@dataclass
class SeedRow:
    table: str
    values: dict


def read_source(source, schema, scoped=False):
    current = None if scoped else schema
    columns, rows, settings, ddl = {}, [], [], []
    for statement in split_sql(source):
        use = re.fullmatch(r"USE\s+`?(\w+)`?", statement, re.I)
        if use:
            current = use[1]
            continue
        # Database creation belongs to prepare, never the data transaction.
        if re.match(r"CREATE DATABASE IF NOT EXISTS\s+`?ecommerce_\w+`?\s", statement, re.I):
            continue
        if current != schema:
            continue
        created = re.match(r"CREATE TABLE IF NOT EXISTS\s+`?(\w+)`?", statement, re.I)
        if created:
            columns[created[1]] = re.findall(r"^\s+`([^`]+)`\s", statement, re.M)
            ddl.append(statement)
            continue
        inserted = re.match(r"INSERT(?: IGNORE)? INTO\s+`?(\w+)`?\s*(\([^)]*\))?\s*VALUES\b", statement, re.I | re.S)
        if inserted:
            table = inserted[1]
            names = ([part.strip().strip("`") for part in inserted[2][1:-1].split(",")]
                     if inserted[2] else columns.get(table))
            if not names or len(names) != len(set(names)):
                raise SeedError("Missing or duplicate column names for " + table)
            for name in names:
                ident(name)
            for raw_row in split_sql(statement[inserted.end():], ",", nested=True):
                if not raw_row.startswith("(") or not raw_row.endswith(")"):
                    raise SeedError("Only VALUES rows are supported for " + table)
                values = split_sql(raw_row[1:-1], ",", nested=True)
                if len(values) != len(names):
                    raise SeedError("Column count differs from seed values for " + table)
                rows.append(SeedRow(table, dict(zip(names, values))))
            continue
        if re.fullmatch(r"SET NAMES utf8mb4", statement, re.I) or re.match(r"SET\s+@\w+\s*=", statement, re.I):
            settings.append(statement)
            continue
        raise SeedError("Unsupported operation in " + schema + "; use INSERT VALUES and a separate migration")
    return rows, settings, ddl
