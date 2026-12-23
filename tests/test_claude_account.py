"""Test offline: solo token finti, mai accessi alla configurazione reale."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import claude_account as app


TOKEN_A = "sk-ant-oat01-" + "a" * 40
TOKEN_B = "sk-ant-oat01-" + "b" * 40
AUTO_MODE = '{"autoMode": {"allow": ["$defaults", "x y"]}}'


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(app, "store", return_value=self.root / "accounts"))
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))

    def test_two_tokens_and_private_permissions(self):
        app.save_token("uno", TOKEN_A)
        app.save_token("due", TOKEN_B)
        self.assertEqual(app.read_token("uno"), TOKEN_A)
        self.assertEqual(app.read_token("due"), TOKEN_B)
        self.assertEqual(app.store().stat().st_mode & 0o777, 0o700)
        self.assertEqual(app.account_path("uno").stat().st_mode & 0o777, 0o600)

    def test_add_does_not_overwrite_and_replace_renews(self):
        app.save_token("uno", TOKEN_A)
        with self.assertRaises(app.AccountError):
            app.save_token("uno", TOKEN_B)
        self.assertEqual(app.read_token("uno"), TOKEN_A)
        app.save_token("uno", TOKEN_B, replace=True)
        self.assertEqual(app.read_token("uno"), TOKEN_B)

    def test_reject_path_traversal(self):
        for name in ("../escape", "/tmp/token", "", "a/b", "A", "-x"):
            with self.subTest(name=name), self.assertRaises(app.AccountError):
                app.save_token(name, TOKEN_A)
        self.assertFalse(app.store().exists())

    def test_missing_token_has_no_fallback(self):
        with patch.object(app.os, "execve") as execute, self.assertRaises(app.AccountError):
            app.launch("missing", [])
        execute.assert_not_called()

    def test_reject_symlink_token(self):
        app.save_token("uno", TOKEN_A)
        app.account_path("due").symlink_to(app.account_path("uno"))
        with self.assertRaises((app.AccountError, OSError)):
            app.read_token("due")
        with self.assertRaises(app.AccountError):
            app.save_token("due", TOKEN_B, replace=True)

    def test_reject_public_token_or_directory(self):
        app.save_token("uno", TOKEN_A)
        app.account_path("uno").chmod(0o644)
        with self.assertRaises(app.AccountError):
            app.read_token("uno")
        app.account_path("uno").chmod(0o600)
        app.store().chmod(0o755)
        with self.assertRaises(app.AccountError):
            app.read_token("uno")

    def test_reject_invalid_token_without_writing(self):
        for token in ("", "api-key", TOKEN_A + "\nextra"):
            with self.assertRaises(app.AccountError):
                app.save_token("uno", token)
        self.assertFalse(app.store().exists())

    def test_conflicting_environment_fails_before_launch(self):
        app.save_token("uno", TOKEN_A)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "fake"}), patch.object(app.os, "execve") as execute:
            with self.assertRaises(app.AccountError):
                app.launch("uno", [])
            execute.assert_not_called()

    def test_settings_with_credentials_fail(self):
        settings = self.root / "settings.json"
        for content in ('{"apiKeyHelper":"some-helper"}',
                        '{"env":{"CLAUDE_CODE_OAUTH_TOKEN":"fake"}}',
                        '{"env":{"ANTHROPIC_API_KEY":"fake"}}',
                        '{"forceLoginMethod":"gateway"}', '{broken', '[]'):
            settings.write_text(content)
            with self.subTest(content=content), self.assertRaises(app.AccountError):
                app.check_settings(settings)
        settings.write_text('{"hooks":{},"env":{"OTHER":"value"}}')
        app.check_settings(settings)

    def test_launch_preserves_config_and_arguments_and_does_not_log_token(self):
        app.save_token("uno", TOKEN_A)
        app.save_token("due", TOKEN_B)
        output = io.StringIO()
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.root / "existing"),
                                     "CLAUDE_CODE_OAUTH_TOKEN": "inherited-token"}), \
                patch.object(app, "check_settings"), \
                patch.object(app.shutil, "which", return_value="/usr/bin/claude"), \
                patch.object(app.os, "execve") as execute, contextlib.redirect_stderr(output):
            app.launch("due", ["--resume", "session with spaces", "--model", "sonnet"])
            binary, args, env = execute.call_args.args
            self.assertEqual(binary, "/usr/bin/claude")
            self.assertEqual(args, [binary, "--resume", "session with spaces", "--model", "sonnet"])
            self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(self.root / "existing"))
            self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], TOKEN_B)
            self.assertEqual(os.environ["CLAUDE_CODE_OAUTH_TOKEN"], "inherited-token")
        self.assertNotIn(TOKEN_A, output.getvalue())
        self.assertNotIn(TOKEN_B, output.getvalue())

    def test_unsupported_auth_flags_fail(self):
        app.save_token("uno", TOKEN_A)
        for args in (["--bare"], ["--bare=x"], ["--settings=x"], ["--settings", "x"], ["--settings"],
                     ["--", "--settings", AUTO_MODE], ["--settings", AUTO_MODE, "--settings", AUTO_MODE]):
            with self.subTest(args=args), patch.object(app.os, "execve") as execute:
                with self.assertRaises(app.AccountError):
                    app.launch("uno", args)
                execute.assert_not_called()

    def test_only_auto_mode_rules_pass_through_settings(self):
        rules = {"allow": ["$defaults", "x"]}
        for value in ({}, [], "autoMode", {"apiKeyHelper": "x"}, {"autoMode": rules, "apiKeyHelper": "x"},
                      {"autoMode": rules, "env": {"ANTHROPIC_API_KEY": "fake"}}, {"autoMode": {}},
                      {"autoMode": []}, {"autoMode": {**rules, "env": ["$defaults"]}},
                      {"autoMode": {"allow": ["x"]}}, {"autoMode": {"allow": "$defaults"}},
                      {"autoMode": {"allow": ["$defaults", {"env": "x"}]}}):
            with self.subTest(value=value), self.assertRaises(app.AccountError):
                app.auto_mode_settings(json.dumps(value))
        settings = self.root / "settings.json"
        settings.write_text(AUTO_MODE)
        with self.assertRaises(app.AccountError):
            app.auto_mode_settings(str(settings))
        self.assertEqual(app.auto_mode_settings(AUTO_MODE), json.loads(AUTO_MODE))

    def test_token_launch_passes_auto_mode_rules(self):
        app.save_token("uno", TOKEN_A)
        for given in (["--settings", AUTO_MODE], ["--settings=" + AUTO_MODE]):
            with self.subTest(given=given), patch.object(app, "check_settings"), \
                    patch.object(app.shutil, "which", return_value="/usr/bin/claude"), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(app.os, "execve") as execute, contextlib.redirect_stderr(io.StringIO()):
                app.launch("uno", ["--model", "sonnet", *given, "--", "ciao"])
                binary, args, _ = execute.call_args.args
                self.assertEqual(args[:2], [binary, "--settings"])
                self.assertEqual(json.loads(args[2]), json.loads(AUTO_MODE))
                self.assertEqual(args[3:], ["--model", "sonnet", "--", "ciao"])

    def test_noninteractive_add_never_reads_secret(self):
        with patch.object(app.sys.stdin, "isatty", return_value=False), \
                patch.object(app.getpass, "getpass") as prompt:
            with self.assertRaises(app.AccountError):
                app.main(["add", "uno"])
            prompt.assert_not_called()


class ProfileTests(unittest.TestCase):
    """Profili con login completo: cartelle finte, nessun accesso a ~/.claude reale."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.base = self.home / ".claude"
        self.base.mkdir(parents=True)
        (self.base / "projects").mkdir()
        (self.base / "settings.json").write_text('{"model":"opus"}')
        (self.home / ".claude.json").write_text(json.dumps({
            "oauthAccount": {"emailAddress": "a@example.com"}, "userID": "secret-id",
            "mcpServers": {"local": {"type": "stdio", "command": "x"}},
            "projects": {"/w": {"hasTrustDialogAccepted": True}},
            "hasCompletedOnboarding": True, "cachedGrowthBookFeatures": {}}))
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(app, "store", return_value=self.root / "accounts"))
        self.stack.enter_context(patch.object(app.Path, "home", return_value=self.home))
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))

    def launch(self, name="uno", args=(), env=None):
        with patch.dict(os.environ, env or {}), \
                patch.object(app, "check_settings"), \
                patch.object(app.shutil, "which", return_value="/usr/bin/claude"), \
                patch.object(app.os, "execve") as execute, \
                contextlib.redirect_stderr(io.StringIO()):
            app.launch_profile(name, list(args))
        return execute.call_args.args

    def test_profile_shares_history_and_settings_but_not_credentials(self):
        binary, args, env = self.launch(args=["--resume"],
                                        env={"CLAUDE_CODE_OAUTH_TOKEN": "inherited"})
        profile = app.profiles_root() / "uno"
        # Prima degli argomenti l'hook dei percorsi dei profili: dopo un "--" sarebbe prompt.
        self.assertEqual(args[:2], [binary, "--settings"])
        self.assertEqual(args[3:], ["--resume"])
        hook, = json.loads(args[2])["hooks"]["PreToolUse"]
        self.assertEqual(hook["matcher"], "Read|Write|Edit|MultiEdit|NotebookEdit|Bash")
        command = hook["hooks"][0]["command"]
        self.assertIn("percorsi_dei_profili.py", command)
        self.assertIn(str(app.profiles_root()), command)
        self.assertIn(str(self.base), command)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(profile))
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
        self.assertEqual(os.readlink(profile / "projects"), str(self.base / "projects"))
        self.assertEqual((profile / "settings.json").read_text(), '{"model":"opus"}')
        self.assertTrue((self.base / "plugins").is_dir())
        self.assertFalse((profile / ".credentials.json").exists())
        self.assertEqual(profile.stat().st_mode & 0o777, 0o700)
        # Una scrittura dal profilo finisce nella cartella condivisa.
        (profile / "history.jsonl").write_text("x\n")
        self.assertEqual((self.base / "history.jsonl").read_text(), "x\n")

    def test_profile_adds_auto_mode_rules_to_its_hook(self):
        _, plain, _ = self.launch()
        _, args, _ = self.launch(args=["--model", "opus", "--settings", AUTO_MODE, "--", "ciao"])
        self.assertEqual(args.count("--settings"), 1)
        self.assertEqual(json.loads(args[2]), {**json.loads(plain[2]), **json.loads(AUTO_MODE)})
        self.assertEqual(args[3:], ["--model", "opus", "--", "ciao"])

    def test_seed_copies_only_safe_keys_once(self):
        self.launch()
        config = app.profiles_root() / "uno" / ".claude.json"
        data = json.loads(config.read_text())
        self.assertEqual(set(data), {"mcpServers", "projects", "hasCompletedOnboarding"})
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        config.write_text('{"oauthAccount":{"emailAddress":"b@example.com"}}')
        self.launch()
        self.assertIn("b@example.com", config.read_text())

    def test_diverged_copy_is_never_overwritten(self):
        self.launch()
        link = app.profiles_root() / "uno" / "settings.json"
        link.unlink()
        link.write_text('{"model":"haiku"}')
        with self.assertRaises(app.AccountError):
            self.launch()
        self.assertEqual(link.read_text(), '{"model":"haiku"}')
        self.assertEqual((self.base / "settings.json").read_text(), '{"model":"opus"}')

    def test_launch_from_inside_profile_keeps_shared_base(self):
        self.launch()
        profile = app.profiles_root() / "uno"
        _, _, env = self.launch("due", env={"CLAUDE_CONFIG_DIR": str(profile)})
        self.assertEqual(os.readlink(app.profiles_root() / "due" / "projects"),
                         str(self.base / "projects"))

    def test_profile_rejects_conflicts_and_bad_names(self):
        for name in ("../x", "A", ""):
            with self.subTest(name=name), self.assertRaises(app.AccountError):
                self.launch(name)
        with self.assertRaises(app.AccountError):
            self.launch(env={"ANTHROPIC_API_KEY": "fake"})
        with self.assertRaises(app.AccountError):
            self.launch(args=["--settings", "x"])
        with self.assertRaises(app.AccountError):
            self.launch(args=["--settings", '{"hooks": {}}'])

    def test_main_profile_command(self):
        with patch.object(app, "launch_profile") as launch:
            app.main(["--login", "uno", "--resume", "abc"])
        launch.assert_called_once_with("uno", ["--resume", "abc"])
        with patch.object(app, "launch") as token_launch:
            app.main(["--token", "uno", "--", "--resume"])
            app.main(["uno", "--resume"])
        self.assertEqual(token_launch.call_args_list[0].args, ("uno", ["--resume"]))
        self.assertEqual(token_launch.call_args_list[1].args, ("uno", ["--resume"]))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            app.main(["--login", "add", "uno"])

    def test_warns_when_profile_has_base_account(self):
        def run():
            output = io.StringIO()
            with patch.object(app, "check_settings"), \
                    patch.object(app.shutil, "which", return_value="/usr/bin/claude"), \
                    patch.object(app.os, "execve"), contextlib.redirect_stderr(output):
                app.launch_profile("uno", [])
            return output.getvalue()
        run()
        profile = app.profiles_root() / "uno"
        (profile / ".credentials.json").write_text("{}")
        config = profile / ".claude.json"
        config.write_text('{"oauthAccount":{"emailAddress":"a@example.com"}}')
        self.assertIn("ATTENZIONE", run())
        config.write_text('{"oauthAccount":{"emailAddress":"b@example.com"}}')
        self.assertNotIn("ATTENZIONE", run())

    def test_list_is_token_only_unless_login(self):
        app.save_token("uno", TOKEN_A)
        self.launch("due")
        for command, expected in ((["list"], "uno\n"), (["--token", "list"], "uno\n"),
                                  (["--login", "list"], "due\n")):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                app.main(command)
            self.assertEqual(output.getvalue(), expected)


SOURCE = Path(app.__file__).resolve()


class ProfilePathHookTests(unittest.TestCase):
    """L'hook che il launcher passa alle sessioni dei profili, lanciato come lo lancia Claude Code: il
    comando scritto in --settings, col JSON della chiamata su stdin. Cartelle temporanee."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.base = self.root / "base"
        self.memory = self.base / "projects" / "-w" / "memory"
        self.memory.mkdir(parents=True)
        (self.base / "plans").mkdir()
        self.profile = self.root / "accounts" / "profiles" / "uno"
        self.profile.mkdir(parents=True)
        for name in ("projects", "plans"):
            (self.profile / name).symlink_to(self.base / name)
        (self.profile / ".claude.json").write_text("{}")
        with patch.object(app, "store", return_value=self.root / "accounts"):
            settings = json.loads(app.profile_paths_settings(self.base))
        self.command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]

    def ask(self, tool, **tool_input):
        data = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input})
        result = subprocess.run(self.command, shell=True, input=data, text=True, capture_output=True,
                                timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout:
            return None, ""
        answer = json.loads(result.stdout)["hookSpecificOutput"]
        return answer["permissionDecision"], answer["permissionDecisionReason"]

    def test_memory_through_the_profile_link_is_sent_to_the_real_path(self):
        through_link = str(self.profile / "projects" / "-w" / "memory" / "nota.md")
        for tool in ("Write", "Edit", "MultiEdit", "Read"):
            with self.subTest(tool=tool):
                decision, reason = self.ask(tool, file_path=through_link)
                self.assertEqual(decision, "deny")
                self.assertIn(f"file_path = {self.memory / 'nota.md'}", reason)

    def test_memory_from_the_real_path_is_allowed(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            with self.subTest(tool=tool):
                self.assertEqual(self.ask(tool, file_path=str(self.memory / "nota.md"))[0], "allow")
        self.assertEqual(self.ask("Write", file_path=str(self.memory / "sotto" / "nota.md"))[0], "allow")

    def test_other_calls_are_left_alone(self):
        cases = [
            ("Read", {"file_path": str(self.memory / "nota.md")}),
            ("Write", {"file_path": str(self.memory / "nota.sh")}),
            ("Write", {"file_path": str(self.base / "projects" / "-w" / "nota.md")}),
            ("Write", {"file_path": str(self.memory / ".." / ".." / "-x" / "memory" / "nota.md")}),
            ("Write", {"file_path": str(self.profile / ".claude.json")}),
            ("Write", {"file_path": str(self.root / "lavoro" / "nota.md")}),
            ("Glob", {"pattern": "*", "path": str(self.profile / "projects")}),
            ("Bash", {"command": f"ls {self.profile}/sessions {self.profile}/projectsX"}),
        ]
        for tool, tool_input in cases:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self.ask(tool, **tool_input), (None, ""))

    def test_memory_symlinked_out_of_the_base_is_not_allowed(self):
        (self.root / "fuori").mkdir()
        (self.memory / "via").symlink_to(self.root / "fuori")
        self.assertEqual(self.ask("Write", file_path=str(self.memory / "via" / "nota.md")), (None, ""))

    def test_bash_through_the_profile_link_gets_the_same_command_without_it(self):
        command = f"cat >> {self.profile}/projects/-w/memory/nota.md <<'FINE'\nriga\nFINE"
        decision, reason = self.ask("Bash", command=command)
        self.assertEqual(decision, "deny")
        self.assertTrue(reason.endswith(f"cat >> {self.memory}/nota.md <<'FINE'\nriga\nFINE"), reason)

    def test_broken_input_says_nothing(self):
        for data in ("non json", "[]", json.dumps({"tool_name": "Write", "tool_input": "x"})):
            with self.subTest(data=data):
                result = subprocess.run(self.command, shell=True, input=data, text=True, capture_output=True,
                                        timeout=30)
                self.assertEqual((result.returncode, result.stdout), (0, ""))


def write_script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


class LoopGuardTests(unittest.TestCase):
    """Caso del 25 novembre 2026: nel PATH un link claude -> claude1, che rilancia
    claude-account. PATH temporanei e un claude finto: mai il vero Claude."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True)
        # Installazione finta: claude-account e' un link al sorgente, come install.sh.
        self.launcher = self.root / "bin" / "claude-account"
        self.launcher.parent.mkdir()
        self.launcher.symlink_to(SOURCE)
        wrapper = write_script(self.root / "bin" / "claude1",
                               f'#!/bin/bash\nexec "{self.launcher}" --login uno "$@"\n')
        # La cartella messa in testa al PATH dalle sessioni del 25 novembre.
        self.loop = self.root / "giro" / "claude"
        self.loop.parent.mkdir()
        self.loop.symlink_to(wrapper)
        self.itself = self.root / "stesso" / "claude"
        self.itself.parent.mkdir()
        self.itself.symlink_to(self.launcher)
        self.real = write_script(self.root / "vero" / "claude",
                                 '#!/bin/sh\necho "VERO CLAUDE $CLAUDE_CONFIG_DIR $*"\n')
        # python3 per lo shebang del launcher, senza /usr/bin nel PATH: li' potrebbe
        # esserci il vero claude.
        write_script(self.root / "python" / "python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(app, "store", return_value=self.root / "accounts"))
        self.stack.enter_context(patch.object(app.Path, "home", return_value=self.home))
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))

    def path(self, *folders):
        return os.pathsep.join(str(self.root / folder) for folder in folders)

    def test_skips_wrapper_and_self_and_finds_real_claude(self):
        output = io.StringIO()
        with patch.dict(os.environ, {"PATH": self.path("giro", "stesso", "vero")}), \
                contextlib.redirect_stderr(output):
            self.assertEqual(app.find_claude(), str(self.real))
        self.assertIn(f"Saltato {self.loop}", output.getvalue())
        self.assertIn(f"Saltato {self.itself}", output.getvalue())

    def test_both_launches_exec_real_claude_without_marker_in_env(self):
        app.save_token("uno", TOKEN_A)
        with patch.dict(os.environ, {"PATH": self.path("giro", "vero")}), \
                patch.object(app, "check_settings"), \
                patch.object(app.os, "execve") as execute, \
                contextlib.redirect_stderr(io.StringIO()):
            app.launch("uno", ["--resume"])
            app.launch_profile("uno", ["--resume"])
            (token_binary, _, token_env), (login_binary, _, login_env) = \
                (call.args for call in execute.call_args_list)
            # Nessun segno di «gia' passato di qui»: un claude1 figlio resta libero.
            self.assertEqual(set(token_env) - set(os.environ), {"CLAUDE_CODE_OAUTH_TOKEN"})
            self.assertEqual(set(login_env) - set(os.environ), {"CLAUDE_CONFIG_DIR"})
        self.assertEqual(token_binary, str(self.real))
        self.assertEqual(login_binary, str(self.real))

    def test_no_good_claude_fails_naming_the_link(self):
        for folders in (("giro",), ("giro", "stesso")):
            with self.subTest(folders=folders), \
                    patch.dict(os.environ, {"PATH": self.path(*folders)}), \
                    patch.object(app, "check_settings"), \
                    patch.object(app.os, "execve") as execute, \
                    self.assertRaises(app.AccountError) as error:
                app.launch_profile("uno", [])
            execute.assert_not_called()
            message = str(error.exception)
            self.assertIn("giro di exec", message)
            self.assertIn(f"{self.loop} -> {self.root.resolve() / 'bin' / 'claude1'}", message)

    def test_large_script_is_not_a_wrapper(self):
        # Un bundle come cli.js puo' citare qualunque testo: non va scartato.
        bundle = write_script(self.root / "npm" / "claude",
                              "#!/usr/bin/env node\n" + "x" * app.WRAPPER_MAX_BYTES + "claude-account\n")
        self.assertFalse(app.leads_back_here(str(bundle)))
        self.assertFalse(app.leads_back_here(str(self.real)))
        self.assertTrue(app.leads_back_here(str(self.loop)))
        self.assertTrue(app.leads_back_here(str(self.itself)))

    def run_wrapper(self, *folders):
        # Il giro vero, in un processo separato: senza la guardia finirebbe nel timeout.
        env = {"HOME": str(self.home), "PATH": self.path(*folders, "python")}
        return subprocess.run([str(self.loop), "--resume", "x"], cwd=self.root, env=env,
                              text=True, capture_output=True, timeout=30)

    def test_end_to_end_loop_reaches_real_claude(self):
        result = self.run_wrapper("giro", "vero")
        self.assertEqual(result.returncode, 0, result.stderr)
        profile = self.home / ".local/share/claude-subscriptions/profiles/uno"
        self.assertTrue(result.stdout.startswith(f"VERO CLAUDE {profile} --settings "), result.stdout)
        self.assertTrue(result.stdout.endswith(" --resume x\n"), result.stdout)
        self.assertIn(f"Saltato {self.root / 'giro' / 'claude'}", result.stderr)

    def test_end_to_end_auto_mode_rules_reach_real_claude(self):
        env = {"HOME": str(self.home), "PATH": self.path("vero", "python")}
        result = subprocess.run([str(self.loop), "--model", "x", "--settings", AUTO_MODE, "--", "ciao"],
                                cwd=self.root, env=env, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("--settings"), 1, result.stdout)
        self.assertIn('"autoMode": {"allow": ["$defaults", "x y"]}', result.stdout)
        self.assertTrue(result.stdout.endswith(" --model x -- ciao\n"), result.stdout)

    def test_end_to_end_without_real_claude_stops_with_error(self):
        result = self.run_wrapper("giro")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("giro di exec", result.stderr)
        self.assertIn(str(self.root / "giro" / "claude"), result.stderr)


if __name__ == "__main__":
    unittest.main()
