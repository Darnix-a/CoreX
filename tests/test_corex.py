import contextlib
import io
import json
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from corexlib import cli, config, doctor, macos_native as corex_macos, runner, settings

with (ROOT / "config.default.toml").open("rb") as handle:
    STOCK = tomllib.load(handle)["commands"]
with (ROOT / "config.macos.toml").open("rb") as handle:
    MACOS = tomllib.load(handle)["commands"]


class CatalogTests(unittest.TestCase):
    def load(self, macos, path=None):
        with mock.patch.object(settings, "IS_MACOS", macos):
            return config.load_config(path or ROOT / "config.default.toml")

    def test_linux_catalog_matches_stock(self):
        cfg = self.load(False)
        self.assertEqual(set(STOCK), set(cfg.commands))
        for action, definition in STOCK.items():
            self.assertEqual(cfg.commands[action].command, definition["command"])
            self.assertEqual(cfg.commands[action].preview_cmd, definition.get("preview_cmd", ""))
            self.assertFalse(cfg.commands[action].unavailable)

    def test_mac_catalog_passes_doctor(self):
        self.assertTrue(set(MACOS) <= set(STOCK))
        cfg = self.load(True)
        self.assertEqual(set(STOCK), set(cfg.commands))
        console = io.StringIO()
        with mock.patch.object(settings, "IS_MACOS", True), contextlib.redirect_stdout(console):
            self.assertFalse(doctor.builtin_doctor(cfg, dry_run=True))
        self.assertIn("100% Clean & Valid", console.getvalue())
        self.assertIn("Unavailable on macOS", console.getvalue())
        for spec in cfg.commands.values():
            if not spec.unavailable:
                with self.subTest(action=spec.id):
                    for command in (spec.command, spec.preview_cmd):
                        self.assertNotRegex(command, r"/proc/|/sys/|systemctl|nmcli|nvidia-smi|journalctl|wl-copy")

    def test_old_copied_catalog_uses_mac_variants_without_editing_user_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            shutil.copyfile(ROOT / "config.default.toml", path)
            original = path.read_bytes()
            cfg = self.load(True, path)
            self.assertEqual(cfg.commands["snap-now"].command, "tmutil localsnapshot")
            self.assertEqual(cfg.commands["fkill"].preview_cmd, MACOS["fkill"]["preview_cmd"])
            self.assertEqual(path.read_bytes(), original)

    def test_local_platform_variant_can_replace_unavailable_action(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text(
                '[commands.cuda-purge.macos]\ncommand = "echo mac"\n'
                '[commands.hash-check]\ndescription = "My description"\n'
                '[commands.custom]\ncommand = "echo generic"\n'
                '[commands.custom.macos]\ncommand = "echo Mac"\n'
            )
            mac = self.load(True, path)
            linux = self.load(False, path)
            self.assertFalse(mac.commands["cuda-purge"].unavailable)
            self.assertEqual(mac.commands["cuda-purge"].command, "echo mac")
            self.assertEqual(mac.commands["hash-check"].description, "My description")
            self.assertEqual(mac.commands["hash-check"].deps, ["shasum", "md5"])
            self.assertEqual(mac.commands["custom"].command, "echo Mac")
            self.assertEqual(linux.commands["custom"].command, "echo generic")

    def test_unavailable_actions_never_execute_linux_command(self):
        cfg = self.load(True)
        with mock.patch.object(runner.subprocess, "run") as process, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                runner.execute_command("cuda-purge", cfg)
            self.assertEqual(error.exception.code, 1)
            runner.execute_command("cuda-purge", cfg, dry_run=True)
            process.assert_not_called()

    def test_builtin_arguments_and_background_dispatch(self):
        cfg = self.load(True)
        with (
            mock.patch.object(settings, "IS_MACOS", True),
            mock.patch.object(runner.shutil, "which", return_value="/usr/local/bin/tool"),
            mock.patch.object(runner, "record_action_usage"),
            mock.patch.object(runner, "dispatch_builtin", return_value=None) as run,
            mock.patch.object(runner, "detach_background") as detach,
        ):
            runner.execute_command("rip-flac", cfg)
            run.assert_called_once_with("rip-audio", cfg, dry_run=False, extra_args=["flac"])
            runner.execute_command("mon-res", cfg, dry_run=True, bg_run=True, extra_args=["60"])
            self.assertIn("__builtin mac-display 60", detach.call_args.args[1])

    def test_warnings_do_not_mutate_system_in_dry_run(self):
        cfg = self.load(True)
        with mock.patch.object(settings, "IS_MACOS", True), mock.patch.object(runner.subprocess, "run") as run:
            with contextlib.redirect_stdout(io.StringIO()):
                runner.execute_command("snap-clean", cfg, dry_run=True)
                runner.execute_command("mon-dual", cfg, dry_run=True)
            run.assert_not_called()


class MacProbeTests(unittest.TestCase):
    def test_apple_silicon_page_size(self):
        stats = (
            "Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
            "Pages free: 65536.\nPages inactive: 32768.\nPages speculative: 16384.\n"
        )
        with mock.patch.object(corex_macos, "output", side_effect=["17179869184", stats]):
            self.assertEqual(corex_macos.memory_mib(), (16384, 1792))

    def test_discover_wifi_interface_without_assuming_en0(self):
        ports = "Hardware Port: Ethernet\nDevice: en0\n\nHardware Port: Wi-Fi\nDevice: en7\n"
        with mock.patch.object(corex_macos, "output", return_value=ports):
            self.assertEqual(corex_macos.wifi_device(), "en7")

    def test_native_launcher_shell_quoting_and_plist(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            executable = home / "it's a CoreX checkout" / "corex"
            with mock.patch.dict(os.environ, HOME=directory):
                launcher = corex_macos.install_launcher(executable, sys.executable, "/opt/homebrew/bin:/usr/bin")
                shell = launcher / "Contents/MacOS/corex-launcher"
                subprocess.run(["sh", "-n", str(shell)], check=True)
                self.assertTrue(os.access(shell, os.X_OK))
                self.assertTrue((launcher / "Contents/Info.plist").is_file())


class CLITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="corex test ")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.env = {**os.environ, "HOME": directory.name, "TERM": "xterm-256color"}

    def run_cli(self, *args, check=True):
        return subprocess.run(
            [str(ROOT / "cx"), *args], env=self.env, cwd=ROOT, text=True,
            capture_output=True, check=check, timeout=30,
        )

    def test_version_consistency(self):
        version = settings.VERSION
        self.assertIn(f"v{version}", self.run_cli("--version").stdout)
        self.assertIn(f"v{version}", self.run_cli("--help").stdout)
        self.assertIn(f"v{version}", self.run_cli("fetch").stdout)
        self.assertIn(f"pkgver={version}.r0", (ROOT / "packaging/PKGBUILD").read_text())
        self.assertIn(f"pkgver = {version}.r0", (ROOT / "packaging/.SRCINFO").read_text())

    def test_cli_uses_native_catalog(self):
        result = self.run_cli("--list")
        self.assertEqual(len(result.stdout.splitlines()), len(STOCK))
        self.assertEqual("unavailable on macOS" in result.stdout, sys.platform == "darwin")
        self.assertIn("100% Clean & Valid", self.run_cli("doctor", "--dry-run").stdout)
        self.assertIn("flac", self.run_cli("rip-flac", "--dry-run").stdout)
        self.assertIn("PROCESS FORENSICS", self.run_cli("proc", str(os.getpid())).stdout)

    def test_launcher_with_fzf(self):
        master, slave = pty.openpty()
        try:
            result = subprocess.run(
                [str(ROOT / "cx"), "--dry-run"], stdin=slave, text=True, check=True,
                capture_output=True, timeout=10, env={**self.env, "FZF_DEFAULT_OPTS": "--filter=calc"},
            )
        finally:
            os.close(slave)
            os.close(master)
        self.assertIn("Built-in action: cx __builtin calc", result.stdout)

    def test_process_arguments_keep_their_order(self):
        parsed, unknown = cli.parse_cli_args(["proc", "100", "--nice", "-1"])
        self.assertEqual(parsed.args, ["100", "--nice", "-1"])
        self.assertEqual(unknown, [])

    def test_pins_and_profile_round_trip(self):
        self.run_cli("pin", "disks")
        self.assertIn("disks", self.run_cli("pinned").stdout)
        profile = self.home / "profile.json"
        self.run_cli("export", str(profile))
        self.run_cli("unpin", "disks")
        self.run_cli("import", str(profile))
        self.assertIn("disks", self.run_cli("pinned").stdout)

    def test_portable_profile_preserves_platform_variants(self):
        original = self.home / "original.toml"
        restored = self.home / "restored.toml"
        profile = self.home / "portable.json"
        original.write_text(
            '[commands.personal-task]\ncommand = "echo portable"\n'
            '[commands.personal-task.macos]\ncommand = "echo Mac"\n'
            '[commands.pw-devices.macos]\ncommand = "echo override"\n'
        )
        restored.write_text("[general]\n")
        self.run_cli("--config", str(original), "export", str(profile))
        exported = json.loads(profile.read_text())
        self.assertEqual(exported["custom_commands"]["personal-task"]["command"], "echo portable")
        self.run_cli("--config", str(restored), "import", str(profile))
        with restored.open("rb") as stream:
            actions = tomllib.load(stream)["commands"]
        self.assertEqual(actions["personal-task"]["macos"]["command"], "echo Mac")
        self.assertEqual(actions["pw-devices"]["macos"]["command"], "echo override")
        result = self.run_cli("--config", str(restored), "personal-task")
        self.assertEqual(result.stdout.strip(), "Mac" if sys.platform == "darwin" else "portable")

    def test_layered_config_honors_disabled_aliases_and_exports_personal_fields(self):
        config = self.home / "personal.toml"
        restored = self.home / "restored.toml"
        export = self.home / "profile.json"
        config.write_text((ROOT / "config.default.toml").read_text().replace(
            '[commands.fetch]', '[commands.fetch]\ndisabled = true'
        ) + '\n[commands.calc.macos]\ndisabled = true\n')
        cli = ("--config", str(config))
        result = self.run_cli(*cli, "corex-fetch", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("disabled", result.stderr)
        self.assertNotIn("fetch\t", self.run_cli(*cli, "--list").stdout)
        self.assertEqual(self.run_cli(*cli, "calc", "1+1", check=False).returncode != 0,
                         sys.platform == "darwin")
        rows = self.run_cli(*cli, "custom-commands", "-l").stdout.splitlines()
        self.assertEqual([row.split("\t")[0] for row in rows], ["calc", "fetch"])
        self.run_cli(*cli, "export", str(export))
        exported = json.loads(export.read_text())
        self.assertEqual(exported["disabled_commands"], ["fetch"])
        self.assertEqual(exported["overrides"], {"calc": {"macos": {"disabled": True}}})
        self.assertNotIn("commands", exported)
        self.run_cli(*cli, "export", "--full", str(export))
        full = json.loads(export.read_text())
        self.assertEqual(full["type"], "full-catalog")
        self.assertNotIn("fetch", full["commands"])
        self.run_cli("--config", str(restored), "import", str(export))
        with restored.open("rb") as handle:
            self.assertEqual(tomllib.load(handle)["commands"],
                             {"calc": {"macos": {"disabled": True}}, "fetch": {"disabled": True}})

    def test_builder_edits_only_the_changed_field(self):
        config = self.home / "builder.toml"
        editing = subprocess.run(
            [str(ROOT / "cx"), "--config", str(config), "edit", "calc"],
            input="1\nMy calculator\n\n\n\n\n\n",
            cwd=ROOT, env=self.env, capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertIn("updated successfully", editing.stdout)
        with config.open("rb") as handle:
            definition = tomllib.load(handle)["commands"]["calc"]
        expected = {"description": "My calculator"}
        self.assertEqual(definition, {"macos": expected} if sys.platform == "darwin" else expected)

    def test_fresh_config_contains_only_user_tables(self):
        result = self.run_cli("--list")
        self.assertEqual(len(result.stdout.splitlines()), len(STOCK))
        with (self.home / ".config/corex/config.toml").open("rb") as handle:
            self.assertEqual(tomllib.load(handle)["commands"], {})

    def test_install_and_uninstall(self):
        config = self.home / ".config/corex/config.toml"
        config.parent.mkdir(parents=True)
        config.write_text('[general]\neditor = "vi"\n')
        subprocess.run(["bash", "install.sh"], cwd=ROOT, env=self.env, check=True, capture_output=True, timeout=30)
        self.assertEqual(config.read_text(), '[general]\neditor = "vi"\n')
        bin_path = self.home / ".local/bin/cx"
        self.assertEqual(bin_path.resolve(), ROOT / "corex")
        launcher = ("Applications/CoreX.app/Contents/Info.plist" if sys.platform == "darwin"
                    else ".local/share/applications/corex.desktop")
        self.assertTrue((self.home / launcher).exists())
        subprocess.run(["bash", "uninstall.sh", "--keep-folder", "-y"], cwd=ROOT, env=self.env,
                       check=True, capture_output=True, timeout=30)
        self.assertFalse(bin_path.exists())
        self.assertFalse((self.home / launcher).exists())
        self.assertTrue((ROOT / "corex").exists())

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS and its SDK")
    def test_mac_native_helper_builds_and_runs(self):
        binary = corex_macos.native_helper(self.home / ".cache/corex", ROOT)
        result = subprocess.check_output([str(binary), "--self-test"], text=True)
        self.assertIn("CoreX native helper", result)
        subprocess.run(["codesign", "--verify", str(binary.parents[2])], check=True)
        self.assertIn("macOS", self.run_cli("sys-info").stdout)
        self.assertIn("STORAGE & PARTITION TELEMETRY", self.run_cli("disks").stdout)
        self.assertEqual(self.run_cli("cuda-purge", check=False).returncode, 1)

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS command-line tools")
    def test_mac_hashes_and_resource_accounting(self):
        sample = self.home / "sample file"
        sample.write_text("CoreX\n")
        result = subprocess.run(
            [str(ROOT / "cx"), "hash-check"], env=self.env,
            input=f"{sample}\n", text=True, capture_output=True, check=True, timeout=10,
        )
        self.assertRegex(result.stdout, r"[a-f0-9]{64}")
        self.assertRegex(result.stdout, r"[a-f0-9]{32}\n")
        result = self.run_cli("perf-stat", "/usr/bin/true")
        self.assertIn("maximum resident set size", result.stderr)

    def test_background_lifecycle_and_duplicate_guard(self):
        config = self.home / "background.toml"
        suffix = uuid.uuid4().hex[:8]
        action = f"qa-{suffix}"
        failing = f"qa-fail-{suffix}"
        unit = f"corex-{action}.service"
        config.write_text(
            f'[commands.{action}]\ncommand = "echo $PWD; exec sleep 40"\n'
            f'[commands.{failing}]\ncommand = "exit 5"\n'
        )
        cli = ("--config", str(config))
        try:
            self.assertIn(unit, self.run_cli(*cli, "--bg", "--dry-run", action).stdout)
            requests = [
                subprocess.Popen(
                    [str(ROOT / "cx"), *cli, "--bg", action], env=self.env, cwd=self.home,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                for _ in range(2)
            ]
            outcomes = [proc.communicate(timeout=15) for proc in requests]
            self.assertEqual([proc.returncode for proc in requests], [0, 0], outcomes)
            self.assertEqual(sum("ALREADY RUNNING" in out for out, _ in outcomes), 1)

            def job_pid():
                output = self.run_cli(*cli, "bg", "list").stdout
                row = next(line for line in output.splitlines() if line.startswith(unit + "\t"))
                return row.split("\t")[2]

            pid = job_pid()
            self.assertIn(pid, self.run_cli(*cli, "bg", "status", unit).stdout)
            deadline = time.monotonic() + 5
            while str(self.home.resolve()) not in self.run_cli(*cli, "bg", "logs", action, "--no-follow").stdout:
                self.assertLess(time.monotonic(), deadline, "Unlogged background command")
                time.sleep(0.05)
            self.run_cli(*cli, "bg", "restart", unit)
            self.assertNotEqual(pid, job_pid())
            self.run_cli(*cli, "bg", "stop", unit)
            self.assertNotIn(unit + "\t", self.run_cli(*cli, "bg", "list").stdout)
            self.assertNotEqual(self.run_cli(*cli, "bg", "status", unit, check=False).returncode, 0)
            self.run_cli(*cli, "--bg", failing)
            deadline = time.monotonic() + 5
            while f"corex-{failing}.service\t" in self.run_cli(*cli, "bg", "list").stdout:
                self.assertLess(time.monotonic(), deadline, "Failed background job was still registered")
                time.sleep(0.05)
        finally:
            self.run_cli(*cli, "bg", "stop", unit, check=False)
            self.run_cli(*cli, "bg", "stop", failing, check=False)


if __name__ == "__main__":
    unittest.main()
