import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMANDS = ("vmkit", "vmkit-check", "vmkit-record", "vmkit-report")
HAVE_MAKE = shutil.which("make") is not None
IN_GIT = os.path.exists(os.path.join(ROOT, ".git")) and shutil.which("git") is not None


def read_version():
    with open(os.path.join(ROOT, "VERSION")) as f:
        return f.read().strip()


def run(argv, **kw):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(argv, capture_output=True, text=True, env=env, timeout=60, **kw)


class Version(unittest.TestCase):
    def test_version_file_is_semver(self):
        self.assertRegex(read_version(), r"^\d+\.\d+\.\d+$")

    def test_cli_prints_version_without_creating_a_work_dir(self):
        with tempfile.TemporaryDirectory() as cwd:
            r = run([os.path.join(ROOT, "bin", "vmkit"), "--version"], cwd=cwd)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout, f"vmkit {read_version()}\n")
            self.assertEqual(os.listdir(cwd), [])

    def test_version_without_user_in_the_environment(self):
        env = {k: v for k, v in os.environ.items() if k != "USER"}
        with tempfile.TemporaryDirectory() as cwd:
            r = subprocess.run([os.path.join(ROOT, "bin", "vmkit"), "--version"], cwd=cwd, env=env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout, f"vmkit {read_version()}\n")

    def test_version_after_a_command_reaches_the_command(self):
        with tempfile.TemporaryDirectory() as td:
            fakebin = os.path.join(td, "bin")
            os.mkdir(fakebin)
            ssh = os.path.join(fakebin, "ssh")
            with open(ssh, "w") as f:
                f.write('#!/bin/sh\nfor a; do last="$a"; done\necho "guest: $last"\n')
            os.chmod(ssh, 0o755)
            env = dict(os.environ, PATH=fakebin + os.pathsep + os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([os.path.join(ROOT, "bin", "vmkit"), "--dir", os.path.join(td, "d"),
                                "ssh", "python3", "--version"], cwd=td, env=env,
                               capture_output=True, text=True, timeout=60)
            self.assertNotIn("vmkit ", r.stdout)
            self.assertIn("--version", r.stdout, r.stderr)

    def test_pkgbuild_matches_version(self):
        with open(os.path.join(ROOT, "packaging", "PKGBUILD")) as f:
            pkgver = re.search(r"^pkgver=(\S+)$", f.read(), re.MULTILINE).group(1)
        self.assertEqual(pkgver, read_version())


@unittest.skipUnless(HAVE_MAKE, "make not installed")
class Install(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="vmkit-install-")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def install(self, src, destdir, prefix):
        r = run(["make", "-C", src, "install", f"DESTDIR={destdir}", f"PREFIX={prefix}"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def assert_installed(self, bindir, cwd):
        for c in COMMANDS:
            p = os.path.join(bindir, c)
            self.assertTrue(os.path.islink(p), p)
            self.assertFalse(os.path.isabs(os.readlink(p)), os.readlink(p))
            self.assertTrue(os.access(p, os.X_OK), p)
        r = run([os.path.join(bindir, "vmkit"), "--version"], cwd=cwd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, f"vmkit {read_version()}\n")
        for c in ("vmkit-check", "vmkit-record", "vmkit-report"):
            r = run([os.path.join(bindir, c), "-h"], cwd=cwd)
            self.assertEqual(r.returncode, 0, c + ": " + r.stderr)
        self.assertEqual(os.listdir(cwd), [])

    def test_destdir_install_is_relocatable(self):
        dest = os.path.join(self.td, "stage")
        self.install(ROOT, dest, "/usr")
        lib = os.path.join(dest, "usr", "lib", "vmkit")
        self.assertTrue(os.path.isfile(os.path.join(lib, "VERSION")))
        self.assertTrue(os.path.isfile(os.path.join(lib, "lib", "vmkit", "qmp.py")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "usr", "share", "licenses", "vmkit", "LICENSE")))
        moved = os.path.join(self.td, "moved")
        shutil.move(os.path.join(dest, "usr"), moved)
        cwd = os.path.join(self.td, "cwd")
        os.mkdir(cwd)
        self.assert_installed(os.path.join(moved, "bin"), cwd)

    def test_destdir_symlink_ignores_host_symlinks_in_bindir(self):
        host = os.path.join(self.td, "host")
        os.makedirs(os.path.join(host, "real", "deep", "bin"))
        os.symlink(os.path.join("real", "deep", "bin"), os.path.join(host, "bin"))
        dest = os.path.join(self.td, "stage")
        r = run(["make", "-C", ROOT, "install", f"DESTDIR={dest}", f"BINDIR={host}/bin",
                 f"PKGLIBDIR={host}/lib/vmkit", f"PREFIX={host}"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        link = os.path.join(dest + host, "bin", "vmkit")
        self.assertEqual(os.readlink(link), os.path.join("..", "lib", "vmkit", "bin", "vmkit"))
        r = run([link, "--version"], cwd=self.td)
        self.assertEqual(r.stdout, f"vmkit {read_version()}\n", r.stderr)

    def test_bindir_equal_to_the_program_bin_dir_keeps_real_scripts(self):
        prefix = os.path.join(self.td, "p")
        r = run(["make", "-C", ROOT, "install", f"PREFIX={prefix}", f"BINDIR={prefix}/bin", f"PKGLIBDIR={prefix}"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cwd = os.path.join(self.td, "cwd")
        os.mkdir(cwd)
        for c in COMMANDS:
            self.assertFalse(os.path.islink(os.path.join(prefix, "bin", c)), c)
        r = run([os.path.join(prefix, "bin", "vmkit"), "--version"], cwd=cwd)
        self.assertEqual(r.stdout, f"vmkit {read_version()}\n", r.stderr)

    @unittest.skipUnless(IN_GIT, "needs a git checkout for git archive")
    def test_dist_refuses_a_version_that_is_not_committed(self):
        distdir = os.path.join(self.td, "dist")
        r = run(["make", "-C", ROOT, "dist", "VERSION=9.9.9", f"DISTDIR={distdir}"])
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertFalse(os.path.exists(os.path.join(distdir, "vmkit-9.9.9.tar.gz")))

    def test_prefix_install_and_uninstall(self):
        prefix = os.path.join(self.td, "prefix")
        self.install(ROOT, "", prefix)
        cwd = os.path.join(self.td, "cwd")
        os.mkdir(cwd)
        self.assert_installed(os.path.join(prefix, "bin"), cwd)
        r = run(["make", "-C", ROOT, "uninstall", f"PREFIX={prefix}"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        left = [os.path.join(d, f) for d, _, fs in os.walk(prefix) for f in fs]
        self.assertEqual(left, [])
        self.assertFalse(os.path.exists(os.path.join(prefix, "lib", "vmkit")))

    @unittest.skipUnless(IN_GIT, "needs a git checkout for git archive")
    def test_dist_tarball_installs(self):
        distdir = os.path.join(self.td, "dist")
        r = run(["make", "-C", ROOT, "dist", f"DISTDIR={distdir}"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        name = f"vmkit-{read_version()}"
        tarball = os.path.join(distdir, name + ".tar.gz")
        with tarfile.open(tarball) as t:
            self.assertTrue(all(n == name or n.startswith(name + "/") for n in t.getnames()))
            t.extractall(self.td, filter="data")
        prefix = os.path.join(self.td, "prefix")
        self.install(os.path.join(self.td, name), "", prefix)
        cwd = os.path.join(self.td, "cwd")
        os.mkdir(cwd)
        self.assert_installed(os.path.join(prefix, "bin"), cwd)


if __name__ == "__main__":
    unittest.main()
