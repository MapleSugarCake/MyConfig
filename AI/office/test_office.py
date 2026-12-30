"""Local acceptance exercises. All Git writes stay inside disposable examples."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skill/workspace-init/scripts/office.py"


class OfficeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="office-v1-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "中文 项目"
        self.repo = self.root / "工程"
        self.desk = self.root / "主管办公室/项目管理/办公桌.md"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Office Test", GIT_COMMITTER_NAME="Office Test",
                        GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid",
                        PYTHONUTF8="1")

    def cmd(self, *args, fail=False):
        result = subprocess.run(args, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode != 0, fail, (args, result.stdout, result.stderr))
        return (result.stdout + result.stderr).strip() if fail else result.stdout.strip()

    def git(self, path, *args, **kw):
        return self.cmd("git", "-c", "core.quotePath=false", "-C", path, *args, **kw)

    def office(self, mode, *options, **kw):
        return self.cmd(sys.executable, SCRIPT, mode, self.repo, "--base", "trunk", *options, **kw)

    def save(self, path, message):
        self.git(path, "add", "-A")
        self.git(path, "commit", "-m", message)
        return self.git(path, "rev-parse", "HEAD")

    def existing(self):
        self.repo.mkdir(parents=True)
        self.git(self.repo, "init", "-b", "trunk")
        (self.repo / "AGENTS.md").write_text("保留原规则\n", encoding="utf-8")
        (self.repo / "config").write_text("a")
        return self.save(self.repo, "original")

    def snapshot(self):
        return {f.relative_to(self.root): (f.read_bytes(), f.stat().st_mtime_ns)
                for f in self.root.rglob("*") if f.is_file()}

    def assert_layout(self, branch="trunk"):
        rules = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        desk = self.desk.read_text(encoding="utf-8")
        pointer = re.search(r"主工程目录定位 `([^`]+)`", rules)[1]
        self.assertFalse(Path(pointer).is_absolute())
        self.assertEqual((self.repo / pointer).resolve(), self.desk)
        key = re.search(r"workspace-init id=([0-9a-f]+)", rules)[1]
        self.assertIn(f"<!-- workspace-init id={key} -->", desk)
        for h in ("主管速览", "本轮目标", "工作计划", "当前决定", "工作交接"):
            self.assertIn("## " + h, desk.splitlines())
        self.assertNotIn(str(self.root), rules + desk)
        self.assertNotIn("{{", rules + desk)
        self.assertEqual(self.git(self.repo, "branch", "--show-current"), branch)
        self.assertFalse(self.git(self.repo, "--no-optional-locks", "status", "--porcelain"))

    def test_new_preview_repeat_and_desk_progress(self):
        args = ("new", "--goal", "本地播放")
        self.office(*args)
        self.assertFalse(self.root.exists())
        self.office(*args, "--apply")
        self.assert_layout()
        self.assertNotIn("本地播放", self.git(self.repo, "show", "HEAD:AGENTS.md"))
        self.assertIn("本地播放", self.desk.read_text(encoding="utf-8"))
        self.assertEqual({p for p in self.root.rglob("*") if ".git" not in p.parts},
                         {self.repo, self.repo / "AGENTS.md", self.desk.parent.parent,
                          self.desk.parent, self.desk})
        self.assertEqual(self.git(self.repo, "branch", "--format=%(refname:short)"), "trunk")
        self.assertEqual(self.git(self.repo, "ls-tree", "-r", "--name-only", "HEAD"), "AGENTS.md")
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 1)
        self.desk.write_bytes(self.desk.read_bytes() + "T2 等待回报\n".encode())
        before = self.snapshot()
        self.office(*args, "--apply")
        self.office("new", "--apply", "--goal", "不覆盖")
        self.assertEqual(before, self.snapshot())

    def test_two_modes_and_no_writes_on_invalid_input(self):
        for mode, args in (("upgrade", ()), ("check", ()), ("new", ("--migrate-board",)),
                           ("new", ("--confirm", "abc")), ("new", ("--probe-management",)),
                           ("new", ("--goal", "含\n多行")), ("new", ("--check", "   ")),
                           ("new", ("--map", "x<!-- workspace-init id=假 -->")),
                           ("new", ("--management", "../目录 ")), ("new", ("--base", "trunk ")),
                           ("new", ("--resume", "b" * 32)), ("new", ("--resume", " " + "a" * 32))):
            for apply in ((), ("--apply",)):
                with self.subTest(mode=mode, args=args, apply=apply):
                    self.office(mode, *args, *apply, fail=True)
                    self.assertFalse(self.root.exists())

    def test_trim_descriptions_keep_limits_and_check(self):
        args = ("new", "--goal", " 修复播放 | 仅演示，不合并　", "--map", "\t入口  ",
                "--check", "  python -m unittest  ")
        preview = self.office(*args)
        self.assertTrue(preview.startswith("仅预览，未写入"))
        self.assertIn("管理目录未试写", preview)
        self.assertFalse(self.root.exists())
        result = self.office(*args, "--apply")
        self.assertIn("办公桌已创建并回读一致", result)
        self.assert_layout()
        rules = (self.repo / "AGENTS.md").read_text(encoding="utf-8").splitlines()
        self.assertNotIn("修复播放", "\n".join(rules))
        for line in ("- 地图｜入口", "- 验证｜python -m unittest"):
            self.assertIn(line, rules)
        desk = self.desk.read_text(encoding="utf-8")
        for item in ("讨论中", "暂无验收", "暂无业务交付", "首个场景", "修复播放 | 仅演示，不合并"):
            self.assertIn(item, desk)

    def test_no_business_parsing_or_rewrite(self):
        self.office("new", "--apply")
        marker = self.desk.read_bytes().splitlines()[1]
        self.desk.write_bytes(marker + "\n# 完全自定义\n阶段　演练\n- 下一步　发布｜已撤销\n".encode())
        before = self.snapshot()
        for options in ((), ("--apply",)):
            result = self.office("new", *options)
            self.assertIn("办公桌已读取", result)
            self.assertIn("已有办公桌更新待验证", result)
            for label in ("阶段", "下一步", "发布", "演练"):
                self.assertNotIn(label, result)
        self.assertEqual(before, self.snapshot())

    def test_adopt_initial_state_and_ordinary_names(self):
        self.existing()
        board = self.repo / ".office/项目看板.md"
        board.parent.mkdir()
        board.write_bytes(b"ordinary business document")
        base = self.save(self.repo, "business")
        self.git(self.repo, "branch", "office")
        self.office("adopt", "--apply", "--check", "  make test  ")
        self.assert_layout()
        text = self.desk.read_text(encoding="utf-8")
        for item in ("接管盘点中", "业务阶段待核实", "最近验收版本　待核实", "已有成果", "既有决定待复核",
                     "未完成工作", "授权", "决定依据"):
            self.assertIn(item, text)
        for item in ("接入分支", "待集成", "暂无", "首个", "仅完成筹建", "尚未开始", "ordinary business document"):
            self.assertNotIn(item, text)
        self.assertIn("- 验证｜make test", (self.repo / "AGENTS.md").read_text(encoding="utf-8").splitlines())
        self.assertEqual(base, self.git(self.repo, "rev-parse", "office"))
        self.assertEqual("AGENTS.md", self.git(self.repo, "diff", "--name-only", base, "HEAD"))
        self.assertEqual(board.read_bytes(), b"ordinary business document")

    def test_unknown_marker_and_conflicting_navigation_stop_before_write(self):
        self.existing()
        for item in ("<!-- workspace-init unknown -->", "- 助理入口｜从主工程目录定位 `../other`"):
            (self.repo / "AGENTS.md").write_bytes(item.encode())
            self.save(self.repo, "custom")
            before = self.snapshot()
            for options in ((), ("--apply",)):
                self.office("adopt", *options, fail=True)
                self.assertEqual(before, self.snapshot())

    def test_lost_desk_cannot_be_recreated_from_id(self):
        self.office("new", "--apply")
        identity = re.search(rb"id=(\w+)", self.desk.read_bytes())[1].decode()
        self.desk.write_bytes(self.desk.read_bytes() + "验收决定".encode())
        self.desk.unlink()
        before = self.snapshot()
        for options in ((), ("--resume", identity)):
            self.assertIn("独立备份", self.office("new", *options, "--apply", fail=True))
            self.assertEqual(before, self.snapshot())

    def guarded_check(self, deny, *args, mode="new", fail=True):
        # Model client boundaries even if OS permission hints look permissive.
        guard = """
import os, runpy, sys
from pathlib import Path
desk, deny, script, repo = sys.argv[1:5]
if deny == 'folder':
    original = Path.lstat
    def restricted(path, *args, **kwargs):
        if path == Path(desk).parent:
            raise PermissionError('management folder denied')
        return original(path, *args, **kwargs)
    Path.lstat = restricted
def audit(event, args):
    if deny == 'publish' and event in ('os.rename', 'os.link') and str(args[1]) == desk:
        raise PermissionError('publication denied')
    if event != 'open' or not isinstance(args[0], str):
        return
    path = Path(args[0])
    if path == Path(desk) and deny == 'read':
        raise PermissionError('desk denied')
    if path.parent == Path(desk).parent and args[2] & os.O_CREAT and deny == 'directory':
        raise PermissionError('directory denied')
sys.addaudithook(audit)
sys.argv = [script, sys.argv[5], repo, '--base', 'trunk', *sys.argv[6:]]
runpy.run_path(script, run_name='__main__')
"""
        return self.cmd(sys.executable, "-c", guard, self.desk, deny, SCRIPT, self.repo, mode, *args, fail=fail)

    def test_published_but_readback_unconfirmed(self):
        # The final file exists even though the assistant cannot yet confirm its contents.
        result = self.guarded_check("read", "--apply", mode="new")
        self.assertTrue(self.desk.is_file())
        self.assertIn("保存结果未确认", result)
        self.assertIn(str(self.desk), result)
        self.assertNotIn("办公桌已创建并回读一致", result)
        self.assertNotIn("办公桌未保存", result)
        before = self.snapshot()
        self.assertIn("办公桌已读取", self.office("new"))
        self.assertEqual(before, self.snapshot())

    def test_unavailable_management_and_recovery(self):
        self.office("new", "--apply")
        before = self.snapshot()
        preview = self.guarded_check("folder")
        for item in ("仅预览，未写入", "工程规则已读取", "客户端自动加载待验证", "目录访问", str(self.desk.parent)):
            self.assertIn(item, preview)
        self.assertNotIn("未保存", preview)
        self.assertNotIn("补记", preview)
        denied = self.guarded_check("read")
        self.assertIn("读取权限", denied)
        self.assertIn(str(self.desk.parent), denied)
        self.assertIn("仅附加", denied)
        self.assertNotIn("办公桌已读取", denied)
        self.assertEqual(before, self.snapshot())
        self.assertIn("办公桌已读取", self.office("new"))
        self.assertEqual(before, self.snapshot())

    def test_denied_creation_before_adoption(self):
        base = self.existing()
        denied = self.guarded_check("directory", "--apply", mode="adopt")
        self.assertIn("创建目录和写入权限", denied)
        self.assertNotIn("办公桌已创建", denied)
        self.assertFalse(self.desk.exists())
        self.assertEqual(base, self.git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual("trunk", self.git(self.repo, "branch", "--show-current"))
        self.assertFalse(self.git(self.repo, "status", "--porcelain"))

    def test_custom_location_and_project_collision(self):
        first_dir = "../主管办公室/项目管理/甲"
        self.office("new", "--management", first_dir, "--apply")
        self.desk = self.desk.parent / "甲/办公桌.md"
        first = self.desk.read_bytes()
        self.repo = self.root / "另一个工程"
        for target in (first_dir, first_dir + "/乙", "../主管办公室/项目管理"):
            self.office("new", "--management", target, "--apply", fail=True)
        self.assertFalse(self.repo.exists())
        self.assertEqual(self.desk.read_bytes(), first)
        self.office("new", "--management", "../主管办公室/项目管理/乙", "--apply")
        self.desk = self.desk.parent.parent / "乙/办公桌.md"
        self.office("new", "--apply")
        self.assert_layout()
        self.desk.write_bytes(first)
        before = self.snapshot()
        self.office("new", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_owner_above_office_boundary(self):
        self.existing()
        self.office("adopt", "--management", "../独立管理", "--apply")
        self.repo = self.root / "乙"
        self.existing()
        self.reject_clean("adopt", "--management", "../独立管理/主管办公室/项目管理/乙")
        self.assertFalse((self.root / "独立管理/主管办公室").exists())

    def interrupted_adoption(self):
        self.existing()
        goal = "修复播放 | 仅演示，不合并、不推送"
        result = self.guarded_check("publish", "--goal", goal, "--apply", mode="adopt")
        self.assertIn("publication denied", result)
        key = re.search(r"--resume ([0-9a-f]{32})", result)[1]
        self.assertFalse(self.desk.exists())
        return ("adopt", "--goal", goal, "--resume", key)

    def test_pending_parent_blocks_child_and_resumes(self):
        args = self.interrupted_adoption()
        first = self.repo
        tip = self.git(first, "rev-parse", "HEAD")
        self.repo = self.root / "乙"
        self.existing()
        self.reject_clean("adopt", "--management", "../主管办公室/项目管理/乙")
        self.assertFalse((self.desk.parent / "乙").exists())
        self.repo = first
        before = self.snapshot()
        self.office(*args)
        self.assertEqual(before, self.snapshot())
        self.office(*args, "--apply")
        self.assert_layout()
        self.assertEqual(self.git(first, "rev-parse", "HEAD"), tip)
        self.assertEqual([self.desk], list(self.desk.parent.iterdir()))
        text = self.desk.read_text(encoding="utf-8")
        self.assertIn(args[2], text)
        self.assertIn(args[-1], text)

    def test_resume_reports_extra_file_without_consuming_receipt(self):
        args = self.interrupted_adoption()
        extra = self.desk.parent / "desktop.ini"
        extra.write_bytes(b"keep")
        before = self.snapshot()
        for options in ((), ("--apply",)):
            error = self.office(*args, *options, fail=True)
            self.assertIn("额外", error)
            self.assertIn(str(self.desk.parent), error)
            self.assertEqual(before, self.snapshot())

    def test_management_with_existing_records(self):
        self.desk.parent.mkdir(parents=True)
        (self.desk.parent / "现行决策.md").write_bytes(b"other project")
        before = self.snapshot()
        self.office("new", fail=True)
        self.office("new", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.repo.exists())

    def test_global_ignore_before_init(self):
        self.root.mkdir(parents=True)
        ignore = self.root / "global ignore"
        ignore.write_bytes(b"**/*.md\n")
        self.env["GIT_CONFIG_GLOBAL"] = str(self.root / "config")
        self.git(self.root, "config", "--global", "core.excludesFile", ignore.as_posix())
        before = self.snapshot()
        for args in ((), ("--apply",)):
            self.assertIn("忽略", self.office("new", *args, fail=True))
            self.assertFalse(self.repo.exists())
            self.assertFalse(self.desk.parent.exists())
        self.assertEqual(before, self.snapshot())
        ignore.write_bytes(b"*.md\n!/AGENTS.md\n")
        self.office("new", "--apply")
        self.assert_layout()

    def test_actual_branch_navigation(self):
        self.office("new", "--apply")
        self.git(self.repo, "switch", "-c", "feature")
        (self.repo / "AGENTS.md").write_bytes(b"# obsolete\n")
        self.save(self.repo, "old feature")
        before = self.snapshot()
        report = self.office("new", "--apply", fail=True)
        self.assertIn("feature", report)
        self.assertIn("当前", report)
        self.assertEqual(before, self.snapshot())

    def test_unsafe_paths(self):
        self.existing()
        other = self.root / "other"
        other.mkdir()
        self.git(other, "init", "-b", "trunk")
        for location in ("项目管理", "../other/项目管理", "../主管办公室/私人区域/项目管理",
                         "../主管办公室/个人资料/项目管理", "../项目管理/主管办公室/草稿",
                         "../主管办公室/项目管理/主管办公室/项目管理", "../主管办公室", self.root.as_posix()):
            before = self.snapshot()
            self.office("adopt", "--management", location, "--apply", fail=True)
            self.assertEqual(before, self.snapshot())
        self.desk.parent.parent.write_bytes(b"private")
        before = self.snapshot()
        self.office("adopt", fail=True)
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def reject_clean(self, *args):
        before = self.snapshot()
        for options in ((), ("--apply",)):
            self.office(*args, *options, fail=True)
            self.assertEqual(before, self.snapshot())

    def test_empty_repo_and_independent_management(self):
        self.repo.mkdir(parents=True)
        self.git(self.repo, "init", "-b", "trunk")
        self.reject_clean("adopt")
        self.office("new", "--management", "../独立管理", "--apply")
        self.desk = self.root / "独立管理/办公桌.md"
        self.assert_layout()
        self.assertEqual(self.git(self.repo, "rev-list", "--count", "HEAD"), "1")
        self.reject_clean("new", "--management", "../其他")

    def test_existing_branch_and_checkout_guards(self):
        base = self.existing()
        name = "chore/setup-workspace"
        self.git(self.repo, "switch", "-c", name)
        self.reject_clean("adopt")
        self.git(self.repo, "switch", "--detach")
        self.reject_clean("adopt")
        self.git(self.repo, "switch", "trunk")
        self.office("adopt", "--apply")
        self.assertEqual(self.git(self.repo, "rev-parse", name), base)
        self.assertEqual(self.git(self.repo, "rev-parse", "trunk^"), base)
        self.assert_layout()

    def check_append(self, content, error=None, *, whitespace=None, attributes=None):
        self.env["LC_ALL"] = "C"
        self.existing()
        entry = self.repo / "AGENTS.md"
        entry.write_bytes(content)
        if whitespace:
            self.git(self.repo, "config", "core.whitespace", whitespace)
        if attributes:
            (self.repo / ".gitattributes").write_bytes(attributes)
        base = self.save(self.repo, "team rules")
        before = self.snapshot()
        if error:
            for options in ((), ("--apply",)):
                result = self.office("adopt", *options, fail=True)
                self.assertIn("AGENTS.md:2:", result)
                self.assertIn(error, result)
                self.assertEqual(before, self.snapshot())
            self.assertFalse(self.desk.parent.exists())
            return
        self.office("adopt")
        self.assertEqual(before, self.snapshot())
        self.office("adopt", "--apply")
        self.assert_layout()
        self.assertTrue(entry.read_bytes().startswith(content))
        self.assertEqual(base, self.git(self.repo, "rev-parse", "HEAD^"))
        self.assertEqual("AGENTS.md", self.git(self.repo, "diff", "--name-only", base, "HEAD"))

    def test_append_mixed_indent(self):
        self.check_append(b"# Team\n \texample", "space before tab")

    def test_append_conflict_marker(self):
        self.check_append(b"# Team\n<<<<<<< draft", "conflict marker")

    def test_append_unchanged_history(self):
        self.check_append(b"# Team\n \texample\n")

    def test_append_no_newline(self):
        self.check_append(b"# Team\nordinary")

    def test_append_custom_whitespace(self):
        self.check_append(b"# Team\n \texample", whitespace="-space-before-tab")

    def test_append_path_specific_attributes(self):
        self.check_append(b"# Team\n \texample", "space before tab",
                          whitespace="-space-before-tab", attributes=b"/AGENTS.md whitespace=space-before-tab\n")

    def test_git_preflight(self):
        self.existing()
        entry = self.repo / "AGENTS.md"
        entry.write_bytes(b"old  ")
        self.save(self.repo, "unterminated")
        self.reject_clean("adopt")
        entry.write_bytes(b"old  \nnext\n")
        self.save(self.repo, "unchanged whitespace")
        self.git(self.repo, "update-index", "--skip-worktree", "AGENTS.md")
        self.reject_clean("adopt")
        self.git(self.repo, "update-index", "--no-skip-worktree", "AGENTS.md")
        self.git(self.repo, "config", "core.autocrlf", "true")
        self.git(self.repo, "config", "core.safecrlf", "true")
        self.reject_clean("adopt")
        self.git(self.repo, "config", "core.autocrlf", "false")
        self.git(self.repo, "config", "user.useConfigOnly", "true")
        self.env.pop("GIT_AUTHOR_EMAIL")
        self.env.pop("GIT_COMMITTER_EMAIL")
        self.env.pop("EMAIL", None)
        self.reject_clean("adopt")
        self.git(self.repo, "config", "user.email", "test@example.invalid")
        self.office("adopt", "--apply")
        self.assertTrue(entry.read_bytes().startswith(b"old  \nnext\n"))

    def test_preserve_checkout_prefix_and_effective_eol(self):
        self.repo.mkdir(parents=True)
        self.git(self.repo, "init", "-b", "trunk")
        self.git(self.repo, "config", "core.autocrlf", "true")
        entry = self.repo / "AGENTS.md"
        entry.write_bytes("保留原规则\r\n".encode())
        self.save(self.repo, "LF blob with CRLF checkout")
        self.assertFalse(self.git(self.repo, "status", "--porcelain"))
        self.assertIn("i/lf", self.git(self.repo, "ls-files", "--eol", "AGENTS.md"))
        self.office("adopt", "--apply")
        self.assertTrue(entry.read_bytes().startswith("保留原规则\r\n".encode()))
        self.assert_layout()

    def test_preflight_with_attribute_override(self):
        self.existing()
        (self.repo / "AGENTS.md").write_bytes("保留原规则\n".encode())
        (self.repo / ".gitattributes").write_bytes(b"AGENTS.md text eol=lf\n")
        self.save(self.repo, "attributes")
        self.git(self.repo, "config", "core.autocrlf", "true")
        self.git(self.repo, "config", "core.safecrlf", "true")
        self.office("adopt", "--apply")
        self.assert_layout()

    def test_loading_risk_and_preview_only(self):
        self.existing()
        (self.repo / "AGENTS.override.md").write_bytes(b"review required\n")
        (self.repo / "AGENTS.md").write_bytes(b"rule\n" * 10000)
        self.save(self.repo, "protected project")
        before = self.snapshot()
        report = self.office("adopt")
        for message in ("禁止直提", "AGENTS.override.md", "截断", "自动接任待验证", "$workspace-assistant", "trunk:AGENTS.md"):
            self.assertIn(message, report)
        self.assertEqual(before, self.snapshot())

    def test_existing_write_failures(self):
        self.existing()
        entry = self.repo / "AGENTS.md"
        original = entry.read_bytes()
        hook = """
import os, runpy, sys
from pathlib import Path
case, script, repo = sys.argv[1:]
entry = Path(repo) / 'AGENTS.md'
sync = os.fsync
def injected(fd):
    if any(entry.parent.glob('.AGENTS.md.*.tmp')):
        if case == 'write':
            raise OSError('disk full')
        if case == 'race':
            entry.write_bytes(b'concurrent')
    sync(fd)
os.fsync = injected
def replacement(temp, path):
    raise PermissionError('replace denied')
read = Path.read_bytes
def readback(path):
    value = read(path)
    if path == entry and case == 'read' and b'workspace-init id=' in value:
        raise PermissionError('read denied')
    return value
Path.read_bytes = readback
if case == 'replace':
    import importlib.util
    spec = importlib.util.spec_from_file_location('office', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.replace_existing = replacement
    from argparse import Namespace
    try:
        module.main(Namespace(mode='adopt', repo=Path(repo), base='trunk', goal='goal',
                    map='map', check='test', management=None, apply=True, resume=None))
    except PermissionError as e:
        sys.exit(str(e))
else:
    sys.argv = [script, 'adopt', repo, '--base', 'trunk', '--apply']
    runpy.run_path(script, run_name='__main__')
"""
        for case, message in (("write", "disk full"), ("replace", "replace denied"),
                              ("race", "原件已变化"), ("read", "保存结果未确认")):
            report = self.cmd(sys.executable, "-B", "-c", hook, case, SCRIPT, self.repo, fail=True)
            self.assertIn(message, report)
            self.assertFalse(self.desk.exists())
            self.assertFalse(list(self.repo.glob(".AGENTS.md.*.tmp")))
            if case == "read":
                self.assertIn(b"workspace-init id=", entry.read_bytes())
            else:
                self.assertEqual(entry.read_bytes(), b"concurrent" if case == "race" else original)
            self.assertEqual(self.git(self.repo, "show", ":AGENTS.md"), original.decode().strip())
            # Discard only this fixture's pending file and restore the fixture for the next injection.
            pending, = self.desk.parent.glob(".workspace-init-*.tmp")
            pending.unlink()
            entry.write_bytes(original)

    def test_both_modes_resume_before_and_after_commit(self):
        hook = """
import os, runpy, sys
point, script, mode, repo, desk = sys.argv[1:]
def stop(event, args):
    if point == 'before' and event == 'subprocess.Popen' and 'commit' in args[1]:
        os._exit(73)
    if point == 'after' and event in ('os.rename', 'os.link') and str(args[1]) == desk:
        raise PermissionError('publish blocked')
sys.addaudithook(stop)
sys.argv = [script, mode, repo, '--base', 'trunk', '--apply']
runpy.run_path(script, run_name='__main__')
"""
        root = self.root
        for mode in ("new", "adopt"):
            for point in ("before", "after", "altered"):
                with self.subTest(mode=mode, point=point):
                    self.root = root / (mode + point)
                    self.repo = self.root / "工程"
                    self.desk = self.root / "主管办公室/项目管理/办公桌.md"
                    if mode == "adopt":
                        self.existing()
                    result = self.cmd(sys.executable, "-c", hook, "before" if point == "before" else "after",
                                      SCRIPT, mode, self.repo, self.desk, fail=True)
                    key = re.search(r"--resume ([a-f0-9]{32})", result)[1]
                    args = (mode, "--resume", key)
                    self.assertFalse(self.desk.exists())
                    if point == "altered":
                        (self.repo / "extra").write_bytes(b"unrelated")
                        self.git(self.repo, "add", "extra")
                        self.git(self.repo, "commit", "--amend", "--no-edit")
                        self.reject_clean(*args)
                        continue
                    self.office(*args, "--goal", "changed", "--apply", fail=True)
                    self.office(mode, "--resume", "0" * 32, "--apply", fail=True)
                    if point == "before":
                        (self.repo / "AGENTS.md").write_bytes(b"different")
                        self.office(*args, "--apply", fail=True)
                        self.git(self.repo, "restore", "--worktree", "AGENTS.md")
                    else:
                        self.assertIn(self.git(self.repo, "rev-parse", "HEAD"), result)
                    self.office(*args, "--apply")
                    self.assert_layout()
                    self.assertEqual(self.git(self.repo, "rev-list", "--count", "HEAD"),
                                     "1" if mode == "new" else "2")

    def test_dirty_takeover_preserves_index_and_files(self):
        self.existing()
        (self.repo / "config").write_bytes(b"staged")
        self.git(self.repo, "add", "config")
        (self.repo / "config").write_bytes(b"unstaged")
        (self.repo / "AGENTS.md").write_bytes(b"edited")
        (self.repo / "notes").write_bytes(b"untracked")
        before = self.snapshot()
        self.office("adopt", fail=True)
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.git(self.repo, "show", ":config"), "staged")

    def test_ignore_and_staged_candidate(self):
        self.existing()
        (self.repo / "AGENTS.md").unlink()
        (self.repo / ".gitignore").write_bytes(b"AGENTS.md\n")
        self.save(self.repo, "ignore")
        before = self.snapshot()
        self.assertIn("忽略", self.office("adopt", "--apply", fail=True))
        self.assertEqual(before, self.snapshot())
        (self.repo / "项目看板.md").write_bytes(b"draft")
        self.git(self.repo, "add", "项目看板.md")
        before = self.snapshot()
        self.assertIn("未提交", self.office("adopt", "--apply", fail=True))
        self.assertEqual(before, self.snapshot())

    def test_takeover_and_main_inheritance(self):
        base = self.existing()
        before = self.snapshot()
        self.office("adopt")
        self.assertEqual(before, self.snapshot())
        self.office("adopt", "--apply")
        self.assert_layout()
        self.assertIn("保留原规则", self.git(self.repo, "show", "HEAD:AGENTS.md"))
        self.assertEqual(self.git(self.repo, "rev-parse", "trunk^"), base)
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 1)
        before = self.snapshot()
        self.office("adopt", "--apply")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.git(self.repo, "branch", "--format=%(refname:short)"), "trunk")
        self.assertEqual(self.git(self.repo, "diff", "--name-only", base), "AGENTS.md")
        self.git(self.repo, "switch", "-c", "new-feature")
        self.assert_layout("new-feature")
        self.git(self.repo, "switch", "-c", "old-feature", base)
        before = self.snapshot()
        self.assertIn("workspace-init id=", self.git(self.repo, "show", "trunk:AGENTS.md"))
        self.assertNotIn("workspace-init id=", self.git(self.repo, "show", "HEAD:AGENTS.md"))
        self.assertEqual(before, self.snapshot())
        self.git(self.repo, "switch", "trunk")
        self.reject_clean("adopt", "--management", "../other")
        self.desk.rename(self.desk.with_suffix(".saved"))
        before = self.snapshot()
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_marker_alone_cannot_certify_navigation(self):
        self.office("new", "--apply")
        rules = self.repo / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().splitlines(keepends=True)[0] + b"# Custom\n")
        self.save(self.repo, "custom")
        before = self.snapshot()
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_different_parent_cannot_resume(self):
        self.existing()
        hook = """
import os, runpy, sys
def stop(event, args):
    if event == 'subprocess.Popen' and 'commit' in args[1]:
        os._exit(73)
sys.addaudithook(stop)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = self.cmd(sys.executable, "-c", hook, SCRIPT, "adopt", self.repo, "--base", "trunk",
                          "--apply", fail=True)
        identity = re.search(r"--resume ([a-f0-9]{32})", result)[1]
        (self.repo / "config").write_bytes(b"other")
        self.git(self.repo, "commit", "-m", "other", "--", "config")
        self.reject_clean("adopt", "--resume", identity)

    def test_denied_publish_and_retry(self):
        # Inject a single failed file creation after Git succeeds. Forbid reading the private desk.
        self.existing()
        private = self.desk.parent.parent / "办公桌.md"
        private.parent.mkdir()
        private.write_bytes(b"draft")
        probe = """
import os, runpy, sys
target, private, script = sys.argv[1:4]
def guard(event, args):
    if event == 'open' and str(args[0]) == private:
        raise RuntimeError('private access')
    if event in ('os.rename', 'os.link') and str(args[1]) == target:
        raise PermissionError('denied by fixture')
sys.addaudithook(guard)
sys.argv = [script, 'adopt', sys.argv[4], '--base', 'trunk', '--goal', '仅限本地，禁止联网', '--apply']
runpy.run_path(script, run_name='__main__')
"""
        result = self.cmd(sys.executable, "-c", probe, self.desk, private, SCRIPT, self.repo, fail=True)
        self.assertIn("denied by fixture", result)
        self.assertIn("办公桌未保存", result)
        self.assertNotIn("办公桌已创建并回读一致", result)
        self.assertFalse(self.desk.exists())
        tip = self.git(self.repo, "rev-parse", "HEAD")
        identity = re.search(r"workspace-init id=([a-f0-9]+)", self.git(self.repo, "show", "HEAD:AGENTS.md"))[1]
        self.office("adopt", "--apply", fail=True)
        before = self.snapshot()
        self.office("adopt", "--resume", identity, "--goal", "联网", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        args = ("adopt", "--resume", identity, "--goal", "仅限本地，禁止联网")
        self.office(*args, "--check", "changed", "--apply", fail=True)
        self.office(*args, "--base", "other", "--apply", fail=True)
        pending, = self.desk.parent.iterdir()
        payload = pending.read_bytes()
        pending.write_bytes(payload + b"change")
        self.office(*args, "--apply", fail=True)
        self.assertFalse(self.desk.exists())
        pending.write_bytes(payload)
        before = self.snapshot()
        self.office(*args)
        self.assertEqual(before, self.snapshot())
        self.office(*args, "--apply")
        self.assertEqual([self.desk], list(self.desk.parent.iterdir()))
        self.assertIn("当前重点　仅限本地，禁止联网", self.desk.read_text(encoding="utf-8"))
        self.assert_layout()
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), tip)

    def test_serial_work_handoff_and_read_only_review(self):
        self.office("new", "--apply")
        initial = self.git(self.repo, "worktree", "list", "--porcelain")
        self.git(self.repo, "switch", "-c", "fix/T1")
        config = self.repo / "size"
        config.write_bytes(b"16")
        tip = self.save(self.repo, "fix(text): set size")
        self.desk.write_bytes(self.desk.read_bytes() + f"\nT1 {tip} 待验证".encode())
        last = self.desk.read_bytes()
        # A successor and a read-only reviewer use the existing task and a pinned revision.
        self.assertEqual(self.git(self.repo, "branch", "--show-current"), "fix/T1")
        self.assertEqual(int(self.git(self.repo, "show", f"{tip}:size")), 16)
        self.assertEqual(self.git(self.repo, "diff", "trunk", "--name-only"), "size")
        self.git(self.repo, "switch", "trunk")
        self.git(self.repo, "switch", "-c", "feat/T2")
        self.assertFalse(config.exists())
        self.assertEqual(self.desk.read_bytes(), last)
        self.assertEqual(self.git(self.repo, "worktree", "list", "--porcelain"),
                         initial.replace("refs/heads/trunk", "refs/heads/feat/T2"))

    def test_parallel_writers_squash_and_safe_retirement(self):
        self.office("new", "--apply")
        base = self.git(self.repo, "rev-parse", "trunk")
        second = self.root / "员工工位/T2"
        self.git(self.repo, "switch", "-c", "T1")
        self.git(self.repo, "worktree", "add", "-b", "T2", second, base)
        self.assertEqual(len(self.git(second, "worktree", "list").splitlines()), 2)
        # A temporary checkout must not be treated as the assistant's primary project.
        error = self.cmd(sys.executable, SCRIPT, "adopt", second, "--base", "trunk",
                         "--apply", fail=True)
        self.assertIn("主工程", error)
        self.assertFalse((second.parent / "主管办公室").exists())
        for w in (self.repo, second):
            self.assertEqual(self.git(w, "ls-files"), "AGENTS.md")
            self.assertFalse((w / "主管办公室").exists())
        for w in (self.repo, second):
            (w / "output").write_text(self.git(w, "branch", "--show-current"), encoding="utf-8")
        self.assertEqual((self.repo / "output").read_bytes(), b"T1")
        self.assertEqual((second / "output").read_bytes(), b"T2")
        for w in (self.repo, second):
            (w / "output").unlink()
        (self.repo / "size").write_bytes(b"14")
        self.git(self.repo, "add", "size")
        (second / "theme").write_bytes(b"dark")
        self.git(second, "add", "theme")
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--name-only"), "size")
        self.assertEqual(self.git(second, "diff", "--cached", "--name-only"), "theme")
        self.save(self.repo, "wip(text): first")
        (self.repo / "size").write_bytes(b"16")
        first = self.save(self.repo, "fix(text): final")
        (second / ".gitignore").write_bytes(b"output\n")
        self.save(second, "feat(theme): dark")
        # Only the assistant changes the external desk.
        self.desk.write_bytes(self.desk.read_bytes() + b"\nT1 + T2\n")
        self.git(self.repo, "switch", "trunk")
        self.git(self.repo, "merge", "--squash", "T1")
        self.assertEqual(self.git(self.repo, "write-tree"), self.git(self.repo, "rev-parse", first + "^{tree}"))
        final = self.save(self.repo, "fix(text): integrate size")
        self.assertFalse((second / "size").exists())
        self.assertEqual(self.git(second, "rev-parse", "HEAD^"), base)
        self.git(second, "merge", "--no-edit", "trunk")
        self.assertEqual((second / "size").read_bytes(), b"16")
        self.assertEqual((second / "theme").read_bytes(), b"dark")
        self.git(self.repo, "merge", "--squash", "T2")
        self.assertEqual(self.git(self.repo, "write-tree"), self.git(second, "rev-parse", "HEAD^{tree}"))
        self.save(self.repo, "feat(theme): integrate theme")
        self.assertEqual(self.git(self.repo, "rev-list", "--count", f"{base}..trunk"), "2")
        self.desk.write_bytes(self.desk.read_bytes() + f"T1 {final} size=16\n".encode())
        self.assertIn(final.encode(), self.desk.read_bytes())
        for path, expected in ((second / "output", "!! output"), (second / "draft", "?? draft")):
            path.write_bytes(b"keep")
            self.assertIn(expected, self.git(second, "status", "--porcelain", "--ignored"))
            self.assertTrue(path.exists())
        # The review step is important because Git can discard ignored files.
        self.git(self.repo, "worktree", "remove", second, fail=True)
        self.assertTrue((second / "draft").exists())
        self.assertTrue((second / "output").exists())
        self.assert_layout()
        archive = self.root / "retained"
        archive.mkdir()
        for name in ("output", "draft"):
            (second / name).rename(archive / name)
        self.assertFalse(self.git(second, "status", "--porcelain", "--ignored"))
        self.git(self.repo, "worktree", "remove", second)
        self.assertTrue(self.repo.is_dir() and self.desk.is_file())
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
