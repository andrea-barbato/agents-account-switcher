"""Installer tests use isolated temporary directories, never the real command."""
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / 'install.sh'
SOURCE = INSTALLER.parent / 'src/claude_account.py'


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bin = Path(self.temp.name) / 'bin with spaces'

    def install(self, *args):
        return subprocess.run(['bash', str(INSTALLER), '--bin-dir', str(self.bin), *args],
                              text=True, capture_output=True)

    def test_install_and_repeat(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual((self.bin / 'claude-account').resolve(), SOURCE)
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(list(self.bin.glob('*.backup.*')), [])

    def test_existing_file_requires_replace_and_gets_backup(self):
        self.bin.mkdir()
        target = self.bin / 'claude-account'
        target.write_text('existing command')
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(target.read_text(), 'existing command')
        self.assertEqual(self.install('--replace').returncode, 0)
        backup = list(self.bin.glob('claude-account.backup.*/claude-account'))
        self.assertEqual(len(backup), 1)
        self.assertEqual(backup[0].read_text(), 'existing command')
        self.assertEqual(target.resolve(), SOURCE)

    def test_existing_symlink_is_preserved_in_backup(self):
        self.bin.mkdir()
        target = self.bin / 'claude-account'
        target.symlink_to('/missing/old-launcher')
        self.assertEqual(self.install('--replace').returncode, 0)
        # Python 3.10 Path.glob() may omit a broken symlink when the final
        # component is literal. Find the directory, then inspect the link itself.
        backup_dirs = list(self.bin.glob('claude-account.backup.*'))
        self.assertEqual(len(backup_dirs), 1)
        backup = backup_dirs[0] / 'claude-account'
        self.assertTrue(backup.is_symlink())
        self.assertEqual(backup.readlink(), Path('/missing/old-launcher'))

    def test_directory_is_never_replaced(self):
        (self.bin / 'claude-account').mkdir(parents=True)
        self.assertNotEqual(self.install('--replace').returncode, 0)
        self.assertTrue((self.bin / 'claude-account').is_dir())
