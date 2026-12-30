"""Layout/dispatch regression tests. Never start applications or mutate business data."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BACKEND = Path(__file__).resolve().parents[2]
ENTRY = BACKEND / 'dev.ps1'


def invoke(*arguments, cwd=None):
    return subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass',
                           '-File',str(ENTRY),*arguments], cwd=cwd,
                          text=True,encoding='utf-8',capture_output=True,timeout=20)


class EntryTests(unittest.TestCase):
    def plan(self,*arguments):
        with tempfile.TemporaryDirectory(prefix='backend-dispatch-',dir=BACKEND/'tools/tests') as directory:
            result=invoke(*arguments,'-Plan',cwd=directory)
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)

    def test_only_one_public_powershell_entry(self):
        self.assertEqual([p.name for p in BACKEND.glob('*.ps1')],['dev.ps1'])

    def test_help_and_default_e2e_only_list(self):
        for arguments in ((),('e2e',)):
            with self.subTest(arguments=arguments):
                result=invoke(*arguments)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertNotIn('Started',result.stdout)
                self.assertNotIn('Seed applied',result.stdout)
                self.assertNotIn('RESET COMPLETE',result.stdout)

    def test_up_and_seed_resolve_without_working_directory_dependency(self):
        up=self.plan('up','-SkipBuild')
        self.assertEqual(Path(up['Arguments'][2]),BACKEND/'tools/demo_seed/cli.py')
        self.assertEqual(up['Arguments'][3:],['up','--skip-build'])
        for task in ('plan','prepare','apply','verify','new-service'):
            value=self.plan('seed','-Task',task,'-Service','chatbot')
            self.assertEqual(value['Arguments'][3:],[task,'--service','chatbot'])

    def test_start_and_stop_resolve_and_flags_survive(self):
        start=self.plan('start','-SkipBuild','-WithChatbot')
        self.assertEqual(Path(start['File']),BACKEND/'tools/local/start-backend.ps1')
        self.assertEqual(start['Parameters'],{'SkipBuild':True,'WithChatbot':True})
        stop=self.plan('stop')
        self.assertEqual(Path(stop['File']),BACKEND/'tools/local/stop-all.ps1')

    def test_all_business_flows_resolve_and_keep_their_parameters(self):
        for flow in ('admin','cart','catalog','checkout','dispute','order-payout',
                     'promotion','registration','report','social','full'):
            with self.subTest(flow=flow):
                value=self.plan('e2e','-Flow',flow)
                path=Path(value['File'])
                self.assertEqual(path.parent,BACKEND/'tools/e2e')
                self.assertTrue(path.is_file())
        self.assertEqual(len(list((BACKEND/'tools/e2e').glob('e2e-*.ps1'))),11)

    def test_invalid_flow_and_partial_up_are_rejected_before_execution(self):
        for arguments in (('e2e','-Flow','../escape'),('up','-Service','chatbot')):
            result=invoke(*arguments,'-Plan')
            self.assertNotEqual(result.returncode,0)
            self.assertNotIn('Seed applied',result.stdout)

    def test_test_suites_and_smoke_resolve_existing_targets(self):
        for suite in ('tooling','seed','seed-mysql','chatbot','chatbot-mysql'):
            value=self.plan('test','-Suite',suite)
            self.assertEqual(value['Kind'],'native')
            for argument in value['Arguments']:
                if str(argument).startswith(str(BACKEND)):
                    self.assertTrue(Path(argument).exists(),argument)
        value=self.plan('e2e','-Flow','smoke')
        self.assertEqual(Path(value['Arguments'][2]),BACKEND/'tools/e2e/smoke.py')

    def test_gradle_targets_existing_local_scripts(self):
        source=(BACKEND/'build.gradle').read_text()
        for name in ('start-backend.ps1','stop-all.ps1'):
            self.assertIn("file('tools/local/"+name+"')",source)
            self.assertTrue((BACKEND/'tools/local'/name).is_file())

    def test_chatbot_helper_resolves_backend_after_relocation(self):
        helper=str(BACKEND/'tools/local/chatbot-runner.ps1').replace("'","''")
        command=". '"+helper+"'; Get-ChatbotU01Paths | ConvertTo-Json -Compress"
        result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],
            cwd=BACKEND/'tools/tests',text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        values=json.loads(result.stdout)
        self.assertEqual(Path(values['Service']),BACKEND/'chatbot-service')
        self.assertEqual(Path(values['Runtime']),BACKEND/'logs')

    def test_flow_parameters_are_forwarded_as_hashtable(self):
        entry=str(ENTRY).replace("'","''")
        command="& '"+entry+"' e2e -Flow full -FlowParameters @{Label='CLEAN2'} -Plan"
        result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],
            text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['Parameters'],{'Label':'CLEAN2'})

    def test_real_dispatch_forwards_flags_from_another_working_directory(self):
        with tempfile.TemporaryDirectory(prefix='backend-dispatch-', dir=BACKEND/'tools/tests') as directory:
            fixture = Path(directory)
            shutil.copy2(ENTRY, fixture/'dev.ps1')
            local = fixture/'tools/local'
            local.mkdir(parents=True)
            (local/'start-backend.ps1').write_text(
                "param([switch]$SkipBuild, [switch]$WithChatbot)\n"
                "@{skip=[bool]$SkipBuild; chatbot=[bool]$WithChatbot} | ConvertTo-Json\n",
                encoding='utf-8')
            entry = str(fixture/'dev.ps1').replace("'", "''")
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-Command',
                 "& '"+entry+"' start -SkipBuild -WithChatbot"],
                cwd=BACKEND, text=True, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {'skip': True, 'chatbot': True})

    def test_real_native_failure_reaches_the_caller(self):
        with tempfile.TemporaryDirectory(prefix='backend-dispatch-', dir=BACKEND/'tools/tests') as directory:
            fixture = Path(directory)
            shutil.copy2(ENTRY, fixture/'dev.ps1')
            local = fixture/'tools/local'
            local.mkdir(parents=True)
            (local/'status.py').write_text('import sys\nsys.exit(7)\n', encoding='utf-8')
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                 '-File', str(fixture/'dev.ps1'), 'status'],
                cwd=BACKEND, text=True, capture_output=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('failed with exit code 7', result.stderr)

    def test_stop_ownership_excludes_neighbor_repositories_and_non_java_processes(self):
        helper = str(BACKEND/'tools/local/stop-all.ps1').replace("'", "''")
        script = r"""$ErrorActionPreference='Stop'
$tokens=$null; $problems=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile('__HELPER__',[ref]$tokens,[ref]$problems)
$definition=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Test-ProjectServiceProcess'},$true)
. ([scriptblock]::Create($definition.Extent.Text))
$repoRoot='C:\fixture\e-commerce'
$serviceModules=@('cart-service','seller-service')
$commands=@(
 @{Name='java.exe'; CommandLine='java -jar "C:\fixture\e-commerce\backend-microservice\cart-service\app.jar"'},
 @{Name='javaw.exe'; CommandLine='java -cp "C:\FIXTURE\E-COMMERCE\backend-microservice\seller-service\classes" Main'},
 @{Name='java.exe'; CommandLine='java -jar "C:\fixture\e-commerce-copy\backend-microservice\cart-service\app.jar"'},
 @{Name='powershell.exe'; CommandLine='powershell -File "C:\fixture\e-commerce\cart-service.ps1"'},
 @{Name='java.exe'; CommandLine='java -jar "C:\fixture\e-commerce\unrelated\app.jar"'},
 @{Name='java.exe'; CommandLine=$null}
)
@($commands | ForEach-Object { [bool](Test-ProjectServiceProcess ([pscustomobject]$_)) }) | ConvertTo-Json -Compress
""".replace('__HELPER__', helper)
        result = subprocess.run(['powershell.exe', '-NoProfile', '-Command', script],
                                text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [True, True, False, False, False, False])

    def test_all_tool_powershell_files_parse(self):
        files=[ENTRY,*sorted((BACKEND/'tools').rglob('*.ps1'))]
        script="""$ErrorActionPreference='Stop'
$paths = ConvertFrom-Json ([Console]::In.ReadToEnd())
foreach ($path in $paths) {
 $tokens=$null; $problems=$null
 $null=[System.Management.Automation.Language.Parser]::ParseFile($path,[ref]$tokens,[ref]$problems)
 if ($problems.Count) { throw ('Invalid PowerShell: '+[IO.Path]::GetFileName($path)) }
}
"""
        # Pass file names in a process variable; source contains no application settings.
        import os
        script=script.replace("ConvertFrom-Json ([Console]::In.ReadToEnd())","ConvertFrom-Json $env:TOOL_TEST_PATHS")
        result=subprocess.run(['powershell.exe','-NoProfile','-Command',script],
            env={**os.environ,'TOOL_TEST_PATHS':json.dumps([str(p) for p in files])},
            text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':unittest.main()
