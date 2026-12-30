import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import BACKEND, Dataset, apply, build_plan, compile_dataset, dataset_rows, discover, ordered
from sql import SeedError, SeedRow, literal, read_source, split_sql


def column(nullable="YES",default=None,extra=""):
    return {"nullable":nullable,"default":default,"extra":extra}


class SqlTests(unittest.TestCase):
    def test_quotes_comments_nested_and_unicode(self):
        source="-- demo\nINSERT INTO t (id,name) VALUES (UUID(),'Giày; Mây, đỏ'),('2','it''s fine');"
        rows,_,_=read_source(source,"ecommerce_test")
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0].values["name"],"'Giày; Mây, đỏ'")
        self.assertEqual(rows[0].values["id"],"UUID()")

    def test_forbids_destructive_operations(self):
        for source in ["DROP TABLE t;","DELETE FROM t;","TRUNCATE t;","ALTER TABLE t ADD x int;","/*! DELETE FROM t */;"]:
            with self.subTest(source=source),self.assertRaises(SeedError):
                read_source(source,"ecommerce_test")

    def test_legacy_column_order_becomes_named_values(self):
        source="CREATE TABLE IF NOT EXISTS t (\n `id` varchar(36),\n `name` text\n); INSERT INTO t VALUES ('1','Mây');"
        rows,_,_=read_source(source,"ecommerce_test")
        self.assertEqual(rows[0].values,{"id":"'1'","name":"'Mây'"})

    def test_scoped_shared_source_ignores_legacy_catalog(self):
        rows,_,_=read_source("USE ecommerce_catalog; UPDATE t SET x=1; USE ecommerce_user; INSERT INTO t (id) VALUES ('1');",
                             "ecommerce_user",scoped=True)
        self.assertEqual(len(rows),1)

    def test_unclosed_and_mismatched_rows(self):
        for source in ["INSERT INTO t (id) VALUES ('a);","INSERT INTO t (id) VALUES ('a','b');"]:
            with self.assertRaises(SeedError):read_source(source,"ecommerce_test")

    def test_string_values_cannot_become_sql(self):
        value=literal("a'; DELETE FROM t; --")
        self.assertEqual(len(split_sql("INSERT INTO t(id) VALUES ("+value+");")),1)
        with self.assertRaises(SeedError):literal(1.2)


class CompilerTests(unittest.TestCase):
    def dataset(self,**extra):
        config={"version":1,"service":"unit","database":"ecommerce_test",
                "source":"tools/demo_seed/datasets/unit/seed.sql",**extra}
        return Dataset("unit",Path("."),config)

    def compile(self,values,metadata,**config):
        from unittest.mock import patch
        dataset=self.dataset(**config)
        with patch("core.dataset_rows",return_value=([SeedRow("t",values)],[],[])):
            return compile_dataset(dataset,{"t":metadata})[0][-1]

    def test_preserves_existing_rows_and_names_columns(self):
        sql=self.compile({"id":"'1'","name":"'demo'"},{"name":column(),"id":column("NO")})
        self.assertIn("(`id`,`name`)",sql)
        self.assertIn("WHERE NOT EXISTS",sql)
        self.assertIn("ON DUPLICATE KEY UPDATE `id`=`id`",sql)
        self.assertNotIn("IGNORE",sql)

    def test_required_column_fails_before_write(self):
        with self.assertRaisesRegex(SeedError,"required seed values missing new_field"):
            self.compile({"id":"'1'"},{"id":column("NO"),"new_field":column("NO")})

    def test_explicit_default_supports_new_column(self):
        sql=self.compile({"id":"'1'"},{"id":column("NO"),"new_field":column("NO")},defaults={"t":{"new_field":0}})
        self.assertIn("`new_field`",sql)
        self.assertIn("SELECT '1',0",sql)

    def test_opt_in_patch_only_selected_column(self):
        sql=self.compile({"id":"'1'","new_field":"'new'"},{"id":column(),"new_field":column()},
                         patch_columns={"t":["new_field"]})
        self.assertIn("`new_field`=CASE WHEN `id`=VALUES(`id`) THEN VALUES(`new_field`) ELSE `new_field` END",sql)
        self.assertNotIn("UPDATE `id`=",sql)

    def test_generated_id_requires_natural_key(self):
        with self.assertRaisesRegex(SeedError,"natural_keys"):
            self.compile({"id":"UUID()","name":"'demo'"},{"id":column(),"name":column()})
        sql=self.compile({"id":"UUID()","name":"'demo'"},{"id":column(),"name":column()},natural_keys={"t":["name"]})
        self.assertIn("`name` <=> 'demo'",sql)

    def test_natural_key_uses_existing_column_collation(self):
        info={**column(),"collation":"utf8mb4_unicode_ci","charset":"utf8mb4"}
        sql=self.compile({"id":"@product"},{"id":info})
        self.assertIn("CONVERT(@product USING utf8mb4) COLLATE utf8mb4_unicode_ci",sql)

    def test_all_real_datasets_compile_and_have_stable_keys(self):
        for dataset in ordered(discover()):
            rows,_,_=dataset_rows(dataset,1800000000000)
            metadata={}
            for row in rows:
                metadata.setdefault(row.table,{}).update({name:column() for name in row.values})
                metadata[row.table].update({name:column() for name in dataset.config.get("defaults",{}).get(row.table,{})})
            with self.subTest(service=dataset.name):compile_dataset(dataset,metadata,1800000000000)

    def test_plan_failure_never_writes_or_backs_up(self):
        class Database:
            def columns(self,schema):return {}
            def backup(self,*args):raise AssertionError("backup before successful plan")
            def execute(self,*args):raise AssertionError("write before successful plan")
        with self.assertRaises(SeedError):apply(Database(),ordered(discover(),["user"]))

    def test_dependency_selection_and_cycle(self):
        data=discover()
        names=[item.name for item in ordered(data,["chatbot"])]
        self.assertLess(names.index("user"),names.index("chatbot"))
        self.assertIn("order",names)
        self.assertNotIn("notification",names)
        data["user"].config["depends_on"]=["chatbot"]
        with self.assertRaisesRegex(SeedError,"Cycle"):ordered(data)

    def test_unknown_service_rejected(self):
        with self.assertRaisesRegex(SeedError,"Unknown"):ordered(discover(),["typo"])

    def test_apply_guard_transaction_and_backup(self):
        class Database:
            written=[]
            def columns(self,schema):return {}
            def backup(self,*args):self.written.append("backup");return Path("before.sql")
            def execute(self,sql):self.written.append(sql)
        database=Database()
        apply(database,[Dataset("stateless",Path('.'),{"version":1,"service":"stateless","database":"ecommerce_fixture"})])
        self.assertEqual(database.written[0],"backup")
        self.assertIn("GET_LOCK",database.written[1])
        self.assertIn("START TRANSACTION",database.written[1])
        self.assertTrue(database.written[1].endswith("COMMIT;\n"))


class ScaffoldTests(unittest.TestCase):
    def test_new_service_compiles_without_engine_changes_and_cannot_overwrite(self):
        from unittest.mock import patch
        from cli import scaffold
        with tempfile.TemporaryDirectory(prefix='demo-scaffold-') as directory,\
                patch('cli.DATASETS',Path(directory)),contextlib.redirect_stdout(io.StringIO()):
            scaffold('example')
            datasets=discover(Path(directory))
            self.assertEqual(datasets['example'].schema,'ecommerce_example')
            folder=Path(directory)/'example'
            rows,_,ddl=read_source((folder/'schema.sql').read_text()+ (folder/'seed.sql').read_text(),'ecommerce_example')
            self.assertEqual(len(rows),1)
            self.assertEqual(len(ddl),1)
            with self.assertRaisesRegex(SeedError,'already exists'):scaffold('example')
            with self.assertRaises(SeedError):scaffold('../escape')


class FrontendRunnerTests(unittest.TestCase):
    def test_first_install_targets_frontend_independent_of_working_directory(self):
        from unittest.mock import Mock, patch
        from runtime import ensure_frontend
        with tempfile.TemporaryDirectory(prefix='frontend-install-') as directory:
            root = Path(directory)
            backend = root/'backend-microservice'
            frontend = root/'FE'
            backend.mkdir()
            frontend.mkdir()
            npm = root/'npm.cmd'
            npm.touch()
            with patch('runtime.BACKEND', backend), \
                    patch('runtime.local_directory', return_value=root), \
                    patch('runtime.shutil.which', return_value=str(npm)), \
                    patch('runtime.urllib.request.urlopen', side_effect=[OSError(), Mock(status=200)]), \
                    patch('runtime.subprocess.Popen') as launch, \
                    patch('runtime.run') as install:
                ensure_frontend()
            self.assertEqual(install.call_args.args[0], [str(npm), '--prefix', str(frontend), 'ci'])
            self.assertEqual(launch.call_args.kwargs['cwd'], frontend)


class GatewayReadinessTests(unittest.TestCase):
    def response(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value = io.StringIO('{"data":{"items":[]}}')
        return response

    def test_read_waits_for_gateway_discovery_cache_without_replaying_login(self):
        import urllib.error
        from unittest.mock import patch
        from search import request
        unavailable = urllib.error.HTTPError('http://localhost/history', 503, 'Unavailable', {}, io.BytesIO())
        with patch('search.urllib.request.urlopen', side_effect=[unavailable, self.response()]) as send, \
                patch('search.time.sleep') as sleep:
            value = request('/api/v1/buyer/chatbot/conversations', token='fixture-token')
        self.assertEqual(value, {'data': {'items': []}})
        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args.args[0].get_method(), 'GET')
        sleep.assert_called_once_with(2)

    def test_read_retries_transient_connection_errors_and_bad_gateway(self):
        import urllib.error
        from unittest.mock import patch
        from search import request
        for error in (urllib.error.URLError('fixture offline'), TimeoutError(),
                      urllib.error.HTTPError('http://localhost/search', 502, 'Bad gateway', {}, io.BytesIO()),
                      urllib.error.HTTPError('http://localhost/search', 504, 'Timeout', {}, io.BytesIO())):
            with self.subTest(error=type(error).__name__), \
                    patch('search.urllib.request.urlopen', side_effect=[error, self.response()]) as send, \
                    patch('search.time.sleep'):
                request('/api/v1/permitall/products/search')
                self.assertEqual(send.call_count, 2)

    def test_auth_and_owner_errors_are_preserved_without_retry(self):
        import urllib.error
        from unittest.mock import patch
        from search import request
        for code in (400, 401, 403, 404, 500):
            error = urllib.error.HTTPError('http://localhost/history', code, 'fixture', {}, io.BytesIO())
            with self.subTest(code=code), \
                    patch('search.urllib.request.urlopen', side_effect=error) as send, \
                    patch('search.time.sleep') as sleep:
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    request('/api/v1/buyer/chatbot/conversations/other/messages')
                self.assertEqual(raised.exception.code, code)
                send.assert_called_once()
                sleep.assert_not_called()

    def test_write_is_never_retried_on_503(self):
        import urllib.error
        from unittest.mock import patch
        from search import request
        error = urllib.error.HTTPError('http://localhost/reindex', 503, 'fixture', {}, io.BytesIO())
        with patch('search.urllib.request.urlopen', side_effect=error) as send, \
                patch('search.time.sleep') as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                request('/api/v1/admin/product-attributes/reindex', payload={}, token='fixture-token')
            send.assert_called_once()
            sleep.assert_not_called()

    def test_persistent_failure_is_bounded_and_reports_route_without_credentials(self):
        import urllib.error
        from unittest.mock import patch
        from search import request
        error = urllib.error.HTTPError('http://localhost/history', 503, 'fixture-token', {}, io.BytesIO())
        with patch('search.urllib.request.urlopen', side_effect=error) as send, \
                patch('search.time.monotonic', side_effect=[0, 89, 91]), \
                patch('search.time.sleep') as sleep:
            with self.assertRaises(SeedError) as raised:
                request('/api/v1/buyer/chatbot/conversations?private=hidden', token='fixture-token')
        message = str(raised.exception)
        self.assertIn('/api/v1/buyer/chatbot/conversations (HTTP 503)', message)
        self.assertNotIn('fixture-token', message)
        self.assertNotIn('private', message)
        self.assertEqual(send.call_count, 2)
        sleep.assert_called_once_with(1)


class WindowsCredentialTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_dpapi_roundtrip_never_stores_plaintext(self):
        from runtime import protect
        original=b'{"token":"test-credential-not-real"}'
        protected=protect(original)
        self.assertNotIn(original,protected)
        self.assertEqual(protect(protected,decrypt=True),original)


@unittest.skipUnless(sys.platform=="win32","Windows local runner")
class WindowsRunnerTests(unittest.TestCase):
    def launch(self, directory, fail_stop=False):
        from unittest.mock import patch
        from runtime import start_stack
        backend=Path(directory)
        local=backend/'tools/local'
        local.mkdir(parents=True)
        marker=backend/'executed.txt'
        (local/'stop-all.ps1').write_text("throw 'fixture failure'" if fail_stop else "# fixture stop",encoding='utf-8')
        script="""param([string]$DbHost,[int]$DbPort,[string]$DbUser,[string]$DbPassword,
 [switch]$WithNotification,[switch]$WithChatbot,[switch]$WaitForHealth,[switch]$SkipBuild)
if (-not ($WithChatbot -and $WaitForHealth -and $SkipBuild)) { throw 'missing flags' }
if ($DbPassword -ne 'fixture-root') { throw 'environment missing' }
Set-Content -LiteralPath (Join-Path $PSScriptRoot '../../executed.txt') -Value 'ran'
"""
        (local/'run-all.ps1').write_text(script,encoding='utf-8')
        class Database:
            port=3307
            def execute(self,sql):pass
            def root_password(self):return 'fixture-root'
        credentials={'gateway_token':'fixture-gateway','db_user':'fixture-user','db_password':'fixture-db'}
        with patch('runtime.BACKEND',backend),patch('runtime.local_directory',return_value=backend),\
                patch('runtime.runtime_credentials',return_value=credentials),patch('runtime.wait_json'),\
                contextlib.redirect_stdout(io.StringIO()):
            start_stack(Database(),True)
        return marker

    def test_multiline_stdin_actually_runs_with_environment_and_flags(self):
        with tempfile.TemporaryDirectory(prefix='demo-runner-') as directory:
            self.assertTrue(self.launch(directory).is_file())

    def test_failed_stop_prevents_start(self):
        with tempfile.TemporaryDirectory(prefix='demo-runner-') as directory:
            with self.assertRaises(SeedError):self.launch(directory,True)
            self.assertFalse((Path(directory)/'executed.txt').exists())

    def test_e2e_restart_rejects_unrelated_modules_before_accessing_credentials(self):
        from unittest.mock import patch
        from runtime import start_service
        with patch('runtime.runtime_credentials',side_effect=AssertionError('unexpected credential access')):
            with self.assertRaises(SeedError):start_service(None,'unrelated-service')

    def test_e2e_restart_selects_only_requested_module_and_keeps_credentials_in_environment(self):
        from unittest.mock import patch
        from runtime import start_service
        with tempfile.TemporaryDirectory(prefix='e2e-launch-') as directory:
            backend=Path(directory)
            local=backend/'tools/local';local.mkdir(parents=True)
            (local/'run-all.ps1').write_text("""param([string]$OnlyService,[string]$DbHost,[int]$DbPort,
 [string]$DbUser,[string]$DbPassword,[switch]$SkipBuild,[switch]$WaitForHealth)
if ($OnlyService -ne 'seller-service' -or -not $SkipBuild -or -not $WaitForHealth) { throw 'wrong launch' }
if ($DbPassword -ne 'fixture-root' -or $env:SECURITY_GATEWAY_TOKEN -ne 'fixture-gateway') { throw 'wrong environment' }
Set-Content -LiteralPath (Join-Path $PSScriptRoot '../../only-service.txt') -Value $OnlyService
""",encoding='utf-8')
            class Database:
                port=3307
                def root_password(self):return 'fixture-root'
            with patch('runtime.BACKEND',backend),patch('runtime.local_directory',return_value=backend),\
                    patch('runtime.runtime_credentials',return_value={'gateway_token':'fixture-gateway'}):
                start_service(Database(),'seller-service')
            self.assertEqual((backend/'only-service.txt').read_text().strip(),'seller-service')


if __name__=="__main__":unittest.main()
