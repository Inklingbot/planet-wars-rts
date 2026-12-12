"""Compute-node bootstrap checks using fake installers; no network or pip runs."""
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
import setup_tournament_env as setup


def fake_install(command, check, **kwargs):
    if command[1:3] == ['-m', 'venv']:
        environment = Path(command[3])
        python = environment / ('Scripts/python.exe' if setup.os.name == 'nt' else 'bin/python')
        python.parent.mkdir(parents=True, exist_ok=True)
        python.touch()
    elif command[1:4] == ['-m', 'pip', 'install']:
        environment = Path(command[0]).parent.parent
        time.sleep(0.2)
        with (environment.parent / 'installs.txt').open('a') as stream:
            stream.write('install\n')
        (environment / '.installed').touch()
    elif command[1] == '-c':
        code = 0 if (Path(command[0]).parent.parent / '.installed').exists() else 1
        if check and code:
            raise subprocess.CalledProcessError(code, command)
        return SimpleNamespace(returncode=code)
    else:
        raise AssertionError(command)
    return SimpleNamespace(returncode=0)


class GuideEnvironmentTest(unittest.TestCase):
    def root(self, path):
        root = Path(path)
        requirements = root / 'app/src/main/python/requirements.txt'
        requirements.parent.mkdir(parents=True)
        requirements.write_text('numpy>=1.26\n')
        return root

    def test_ready_environment_is_reused_without_reinstall(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.root(temporary)
            first = setup.ensure_environment(root, runner=fake_install)
            second = setup.ensure_environment(root, runner=fake_install)
            self.assertEqual(first, second)
            self.assertEqual((first.parent.parent.parent / 'installs.txt').read_text(), 'install\n')
            self.assertTrue((first.parent.parent / '.ready').is_file())

    def test_changed_requirements_get_an_independent_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.root(temporary)
            first = setup.ensure_environment(root, runner=fake_install)
            (root / 'app/src/main/python/requirements.txt').write_text('numpy>=2\n')
            second = setup.ensure_environment(root, runner=fake_install)
            self.assertNotEqual(first, second)
            self.assertTrue((first.parent.parent / '.ready').is_file())
            self.assertTrue((second.parent.parent / '.ready').is_file())

    def test_failed_install_is_not_marked_ready_and_can_retry(self):
        def fail_pip(command, check, **kwargs):
            if command[1:4] == ['-m', 'pip', 'install']:
                raise subprocess.CalledProcessError(1, command)
            return fake_install(command, check, **kwargs)

        with tempfile.TemporaryDirectory() as temporary:
            root = self.root(temporary)
            with self.assertRaises(subprocess.CalledProcessError):
                setup.ensure_environment(root, runner=fail_pip)
            self.assertEqual(list((root / 'build/tournament-envs').glob('*/.ready')), [])
            python = setup.ensure_environment(root, runner=fake_install)
            self.assertTrue((python.parent.parent / '.ready').is_file())

    def test_two_array_processes_install_only_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = self.root(temporary)
            driver = root / 'fake_setup.py'
            driver.write_text(textwrap.dedent(f'''
                import sys
                sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
                from test_guide_environment import setup, fake_install
                from pathlib import Path
                print(setup.ensure_environment(Path(sys.argv[1]), runner=fake_install))
            '''))
            processes = [subprocess.Popen([sys.executable, str(driver), str(root)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
            try:
                outputs = [p.communicate(timeout=30) for p in processes]
                for process, output in zip(processes, outputs):
                    self.assertEqual(process.returncode, 0, output[1])
                self.assertEqual(outputs[0][0], outputs[1][0])
                self.assertEqual((root / 'build/tournament-envs/installs.txt').read_text(), 'install\n')
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill(); process.wait()


if __name__ == '__main__':
    unittest.main()
