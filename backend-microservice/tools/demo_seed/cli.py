"""PowerShell-friendly demo data command line. Python standard library only."""

import argparse
import json
import re
import sys

from core import DATASETS, DockerMysql, apply, build_plan, discover, ordered, run, verify
from prepare import prepare
from sql import SeedError


def scaffold(name):
    if not name or not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        raise SeedError("Choose a lowercase service name without paths")
    target = DATASETS / name
    if target.exists():
        raise SeedError("Service manifest already exists")
    target.mkdir(parents=True)
    config = {"version":1,"service":name,"database":"ecommerce_"+name.replace("-","_"),
              "depends_on":[],"source":"tools/demo_seed/datasets/"+name+"/seed.sql",
              "schema_source":"tools/demo_seed/datasets/"+name+"/schema.sql",
              "defaults":{},"patch_columns":{},"checks":[{"table":"demo_item","min":1}]}
    (target / "manifest.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf-8")
    (target / "schema.sql").write_text("CREATE TABLE IF NOT EXISTS demo_item (\n  `id` varchar(36) PRIMARY KEY,\n  `name` varchar(255) NOT NULL\n);\n",encoding="utf-8")
    (target / "seed.sql").write_text("INSERT INTO demo_item (id,name) VALUES ('demo-1','Demo item');\n",encoding="utf-8")
    print("Created service manifest, schema and seed. Review and replace demo_item before prepare/apply.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan","prepare","apply","verify","up","new-service","start-service"])
    parser.add_argument("--service", help="comma-separated service names, includes dependencies")
    parser.add_argument("--name", help="new service manifest name")
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "new-service":
            scaffold(args.name)
            return 0
        if args.action == 'start-service':
            from runtime import start_service
            start_service(DockerMysql(), args.service)
            return 0
        datasets = ordered(discover(), args.service.split(",") if args.service else None)
        database = DockerMysql()
        if args.action == "up":
            if args.service:
                raise SeedError("up starts the full stack; select datasets with plan/apply instead")
            from core import BACKEND
            run(["docker","compose","-f",str(BACKEND/"docker-compose.yml"),"up","-d","mysql","kafka","elasticsearch"],timeout=180)
        if args.action in ("prepare","up"):
            backup = prepare(database,datasets)
            print("Schema preparation completed. Backup:",str(backup) if backup else "no existing selected databases")
        if args.action == "prepare":
            return 0
        if args.action == "plan":
            _, report = build_plan(database,datasets)
            print(json.dumps(report,ensure_ascii=True,indent=2))
        if args.action in ("apply","up"):
            report, backup = apply(database,datasets)
            print("Seed applied with existing rows preserved. Backup:",str(backup))
            print(json.dumps(report,ensure_ascii=True))
        if args.action in ("verify","apply","up"):
            results = verify(database,datasets)
            print(json.dumps(results,ensure_ascii=True,indent=2))
        if args.action == "up":
            from runtime import start_stack,ensure_frontend
            from search import sync_search
            start_stack(database,args.skip_build)
            sync_search(database)
            ensure_frontend()
            print("DEMO READY http://localhost:6688/trang-chu")
            print("Buyer customer1@ecommerce.local / Admin@123")
            print("Admin http://localhost:6688/admin/login admin@ecommerce.local / Admin@123")
        return 0
    except (SeedError,ValueError,OSError) as error:
        print("demo-data: " + str(error),file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
