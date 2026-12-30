"""Explicit real-MySQL test, isolated from all existing marketplace containers."""

from datetime import datetime
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import time
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Dataset,DockerMysql,apply,discover,ordered,run,verify
from prepare import prepare
from sql import SeedError


def counts(database,datasets):
    result={}
    for dataset in datasets:
        if not dataset.schema:continue
        tables=database.columns(dataset.schema)
        for table in tables:
            result[dataset.schema+"."+table]=database.query("SELECT COUNT(*) FROM `"+dataset.schema+"`.`"+table+"`;")[0]
    return result


def main():
    name="marketplace-seed-test-"+uuid4().hex[:12]
    password=secrets.token_hex(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    env={**os.environ,"MYSQL_ROOT_PASSWORD":password}
    run(["docker","run","-d","--rm","--name",name,"--label","marketplace.seed-test="+name,
         "-e","MYSQL_ROOT_PASSWORD","-p",f"127.0.0.1:{port}:3306","mysql:8.4"],env=env)
    database=DockerMysql(name,port=port,password=password)
    try:
        deadline=time.monotonic()+90
        while True:
            try:database.query("SELECT 1;");break
            except SeedError:
                if time.monotonic()>deadline:raise
                time.sleep(1)
        datasets=ordered(discover())
        prepare(database,datasets)
        with tempfile.TemporaryDirectory(prefix="seed-test-backups-") as directory:
            apply(database,datasets,Path(directory)/"first")
            first=counts(database,datasets)
            verify(database,datasets)
            database.execute("UPDATE ecommerce_user.customer SET name='Keep my local edit' WHERE id='10000000-0000-0000-0000-000000000001';")
            apply(database,datasets,Path(directory)/"second")
            second=counts(database,datasets)
            assert first==second,(first,second)
            value=database.query("SELECT JSON_QUOTE(name) FROM ecommerce_user.customer WHERE id='10000000-0000-0000-0000-000000000001';")[0]
            assert value=="Keep my local edit"
            print("PASS all manifests on fresh MySQL, second apply preserves every count and existing edits")
            assert first['ecommerce_chatbot.conversation']==4
            assert first['ecommerce_chatbot.message']==16
            assert database.query("SELECT COUNT(*) FROM ecommerce_chatbot.conversation WHERE expires_at > UNIX_TIMESTAMP(CURRENT_TIMESTAMP(3))*1000;")[0]==4
            print("PASS chatbot migration 001, four owner-scoped conversations and sixteen filtered messages")
            # New required column is detected before writes, then a manifest default
            # supplies it. An explicit patch can update only the named seed field.
            database.execute("CREATE TABLE ecommerce_user.demo_extension (id VARCHAR(36) PRIMARY KEY,name VARCHAR(50) NOT NULL,new_field INT NOT NULL);")
            from unittest.mock import patch
            from sql import SeedRow
            extension=Dataset("extension",Path('.'),{"database":"ecommerce_user"})
            with patch('core.dataset_rows',return_value=([SeedRow('demo_extension',{'id':"'demo'",'name':"'Old'"})],[],[])):
                try:apply(database,[extension],Path(directory)/'bad');raise AssertionError('missing value not blocked')
                except SeedError as error:assert 'required seed values' in str(error)
                extension.config['defaults']={'demo_extension':{'new_field':7}}
                apply(database,[extension],Path(directory)/'third')
                extension.config['defaults']['demo_extension']['new_field']=9
                extension.config['patch_columns']={'demo_extension':['new_field']}
                apply(database,[extension],Path(directory)/'fourth')
                assert database.query('SELECT new_field FROM ecommerce_user.demo_extension;')[0]==9
            database.execute("ALTER TABLE ecommerce_user.demo_extension ADD UNIQUE KEY uq_demo_name (name);")
            with patch('core.dataset_rows',return_value=([SeedRow('demo_extension',{'id':"'other'",'name':"'Old'",'new_field':'99'})],[],[])):
                apply(database,[extension],Path(directory)/'unique-conflict')
            assert database.query("SELECT new_field FROM ecommerce_user.demo_extension WHERE id='demo';")[0]==9
            print("PASS opt-in patch cannot overwrite another ID through a secondary unique key")
            print("PASS new required field diagnostics, explicit defaults and opt-in column patch")
            # SQL batch failure closes the connection and rolls back all DML.
            before=database.query('SELECT COUNT(*) FROM ecommerce_chatbot.message;')[0]
            try:
                database.execute("START TRANSACTION;\nINSERT INTO ecommerce_user.demo_extension VALUES ('rollback','x',1);\nINSERT INTO missing_table VALUES (1);\nCOMMIT;")
            except SeedError:pass
            assert database.query("SELECT COUNT(*) FROM ecommerce_user.demo_extension WHERE id='rollback';")[0]==0
            print("PASS transaction rollback on mid-batch error")
    finally:
        label=run(["docker","inspect","--format",'{{index .Config.Labels "marketplace.seed-test"}}',name]).strip()
        if label!=name:raise SeedError("Test container ownership mismatch")
        run(["docker","stop","--time","5",name])
    print("MySQL seed integration PASS; isolated container stopped")


if __name__=="__main__":main()
