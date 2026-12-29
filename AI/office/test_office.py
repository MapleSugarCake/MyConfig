"""Local acceptance exercises. All Git writes stay inside disposable examples."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote

SCRIPT = Path(__file__).resolve().parents[1] / "skill/workspace-init/scripts/office.py"
BOARD = ".office/项目看板.md"
TASK = "chore/setup-workspace"


class OfficeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="office-v1-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "中文 项目"
        self.repo = self.root / "工程"
        self.desk = self.root / "主管办公室/项目管理/办公桌.md"
        self.station = self.root / "助理工位"
        self.board = self.station / BOARD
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
        key = re.search(r"V1\.1 id=([0-9a-f]+)", rules)[1]
        self.assertIn(f"<!-- workspace-init V1.1 id={key} -->", desk)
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
        self.office("upgrade", "--apply", "--goal", "不覆盖")
        self.assertEqual(before, self.snapshot())

    def test_access_evidence_and_no_preview_writes(self):
        preview = self.office("new")
        self.assertTrue(preview.startswith("仅预览，未写入"), preview)
        self.assertIn("客户端自动加载待验证", preview)
        self.assertIn("未试写", preview)
        self.assertFalse(self.root.exists())
        saved = self.office("new", "--apply")
        self.assertIn("办公桌已创建并回读一致", saved)
        before = self.snapshot()
        report = self.office("upgrade")
        for item in (str(self.repo), str(self.desk.parent), "工程规则已读取", "客户端自动加载待验证",
                     "办公桌已读取", "讨论中", "确认场景和边界", "管理目录未试写", "已有办公桌更新待验证"):
            self.assertIn(item, report)
        self.office("upgrade", "--probe-management", fail=True)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn("办公桌已创建", self.office("upgrade", "--apply"))
        self.assertEqual(before, self.snapshot())

    def test_handoff_uses_only_current_fields(self):
        self.office("new", "--apply")
        text = self.desk.read_text(encoding="utf-8")
        history = "\n## 历史\n阶段　发布中\n- 下一步　已撤销的发布\n"
        for fields, expected in (
            ("- **下一步**　继续讨论", "继续讨论"),
            ("- 近期安排　讨论\n### 历史\n- 下一步　发布", "待核实"),
            ("- 下一步　讨论\n- 下一步　发布", "待核实"),
        ):
            with self.subTest(fields=fields):
                draft = text.replace("阶段　讨论中", "状态　讨论中").replace(
                    "- 下一步　确认场景和边界，未获执行授权前继续讨论", fields)
                self.desk.write_bytes((draft + history).encode())
                before = self.snapshot()
                report = self.office("upgrade").splitlines()
                self.assertIn("阶段 待核实", report)
                self.assertIn("下一步 " + expected, report)
                self.assertEqual(before, self.snapshot())

    def guarded_check(self, deny, *args, mode="upgrade", fail=True):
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
    if event == 'os.remove' and deny == 'cleanup' and '.office-probe-' in str(args[0]):
        raise PermissionError('cleanup denied')
    if event != 'open' or not isinstance(args[0], str):
        return
    path = Path(args[0])
    if deny == 'probe-read' and path.name.startswith('.office-probe-') and not args[2] & os.O_CREAT:
        raise PermissionError('probe read denied')
    if path == Path(desk) and (deny == 'read' or args[2] & (os.O_WRONLY | os.O_RDWR)):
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
        self.assertIn("办公桌已读取", self.office("upgrade"))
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
        # A newer decision must survive a retry. The script only rechecks, never replays notes.
        self.desk.write_bytes(self.desk.read_bytes().replace("确认场景和边界".encode(), "先核对新决定".encode()))
        latest = self.snapshot()
        self.assertIn("先核对新决定", self.office("upgrade", "--apply"))
        self.assertEqual(latest, self.snapshot())

    def test_readonly_directory_and_probe_recovery(self):
        self.office("new", "--apply")
        before = self.snapshot()
        self.assertIn("未试写", self.guarded_check("directory", fail=False))
        denied = self.guarded_check("directory", "--apply", "--probe-management")
        for item in ("办公桌已读取", "写入权限", "未保存", str(self.desk.parent)):
            self.assertIn(item, denied)
        self.assertIn("试写文件未保存", denied)
        self.assertNotIn("进度未保存", denied)
        failed = self.guarded_check("probe-read", "--apply", "--probe-management")
        self.assertIn("回读", failed)
        self.assertNotIn("清理成功", failed)
        self.assertEqual(before, self.snapshot())
        self.assertIn("试写、回读和清理成功", self.office("upgrade", "--apply", "--probe-management"))
        self.assertEqual(before, self.snapshot())

    def test_failed_cleanup_blocks_another_probe_until_resolved(self):
        self.office("new", "--apply")
        before = self.snapshot()
        args = ("upgrade", "--apply", "--probe-management")
        report = self.guarded_check("cleanup", *args[1:])
        leftover, = self.desk.parent.glob(".office-probe-*.tmp")
        self.assertIn(str(leftover), report)
        self.assertIn("清理失败", report)
        self.assertNotIn("进度未保存", report)
        pending = self.snapshot()
        self.office("upgrade")
        self.assertIn(str(leftover), self.office(*args, fail=True))
        self.assertEqual(pending, self.snapshot())
        leftover.unlink()  # Simulate authorized cleanup of this specific file.
        self.assertIn("试写、回读和清理成功", self.office(*args))
        self.assertEqual(before, self.snapshot())

    def test_probe_preserves_read_only_desk(self):
        self.office("new", "--apply")
        other = self.desk.with_name(".office-probe-other.tmp")
        other.write_bytes(b"unrelated")
        self.desk.chmod(0o444)
        try:
            before = self.snapshot()
            report = self.guarded_check("file", "--apply", "--probe-management", fail=False)
            self.assertIn("试写、回读和清理成功", report)
            self.assertIn("已有办公桌更新待验证", report)
            self.assertNotIn("已保存", report)
            if not os.access(self.desk, os.W_OK):
                self.assertIn("文件写入权限", report)
            self.assertEqual(before, self.snapshot())
        finally:
            self.desk.chmod(0o644)

    def legacy_pair(self, pending=False):
        self.existing()
        if pending:
            self.git(self.repo, "switch", "-c", "chore/workspace-b2")
        marker = "<!-- workspace-init V1.0 B2 id=" + "b" * 32 + " -->"
        self.desk = self.desk.parent / "独立路径/办公桌.md"
        self.desk.parent.mkdir(parents=True)
        rules = (marker + "\n项目定制\n- 助理入口｜从主工程目录定位 " + chr(96) +
                 "../主管办公室/项目管理/独立路径/办公桌.md" + chr(96) +
                 "。workspace-assistant，员工凭委派。工程主线为 " + chr(96) + "trunk" + chr(96) + "\n")
        (self.repo / "AGENTS.md").write_bytes(rules.encode())
        self.save(self.repo, "legacy entry")
        self.desk.write_bytes((marker + "\n阶段　执行中\n## 主管速览\n- 下一步　复测\n"
                               "## 本轮目标\n保留定制\n## 工作计划\nT1 未完成\n"
                               "## 当前决定\n禁止联网\n## 工作交接\n保留待办\n").encode())

    def test_existing_legacy_pair(self):
        self.legacy_pair()
        before = self.snapshot()
        for options in ((), ("--apply",)):
            self.office("upgrade", *options)
        self.assertEqual(before, self.snapshot())

    def test_bom_preserves_legacy_identity_and_duplicate_checks(self):
        self.legacy_pair()
        rules = self.repo / "AGENTS.md"
        for path in (rules, self.desk):
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.save(self.repo, "UTF-8 BOM")
        before = self.snapshot()
        self.office("upgrade", "--apply")
        self.assertEqual(before, self.snapshot())
        rules.write_bytes(rules.read_bytes() + rules.read_bytes().splitlines()[0][3:] + b"\n")
        self.assertIn("标识缺损或重复", self.office("upgrade", fail=True))

    def test_cross_version_resume_keeps_both_valid_markers(self):
        self.legacy_pair(pending=True)
        rules = self.repo / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().replace(b"\n", "\n- 目标｜仅限本地\n".encode(), 1))
        self.save(self.repo, "old setup interrupted before desk publication")
        self.desk.unlink()
        args = ("adopt", "--resume", "b" * 32, "--goal", "仅限本地")
        self.office(*args, "--apply")
        data = self.desk.read_bytes()
        for version in (b"V1.1", b"V1.0 B2"):
            self.desk.write_bytes(data.replace(b"V1.1", version, 1))
            before = self.snapshot()
            self.office(*args)
            self.office(*args, "--apply")
            self.assertEqual(before, self.snapshot())
        self.desk.write_bytes(data + "追加决定\n".encode())
        before = self.snapshot()
        self.office(*args, "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_pending_legacy_pair(self):
        self.legacy_pair(pending=True)
        before = self.snapshot()
        report = self.office("adopt", "--apply")
        self.assertIn("chore/workspace-b2", report)
        self.assertIn("待集成", report)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(TASK, self.git(self.repo, "branch", "--list"))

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
        self.office("upgrade", "--apply")
        self.assert_layout()
        self.desk.write_bytes(first)
        before = self.snapshot()
        self.office("upgrade", "--apply", fail=True)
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

    def test_other_station_candidate(self):
        self.existing()
        other = self.root / "工位"
        self.git(self.repo, "worktree", "add", "-b", "feature", other)
        old = other / "项目看板.md"
        old.write_bytes(b"do not read")
        self.git(other, "add", old.name)
        old.unlink()
        before = self.snapshot()
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_unregistered_legacy_station(self):
        self.existing()
        self.board.parent.mkdir(parents=True)
        self.board.write_bytes(b"\xff")
        before = self.snapshot()
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_actual_branch_navigation(self):
        self.office("new", "--apply")
        self.git(self.repo, "switch", "-c", "feature")
        (self.repo / "AGENTS.md").write_bytes(b"# obsolete\n")
        self.save(self.repo, "old feature")
        before = self.snapshot()
        report = self.office("upgrade", "--apply", fail=True)
        self.assertIn("feature", report)
        self.assertIn("当前", report)
        self.assertEqual(before, self.snapshot())

    def test_unsafe_paths(self):
        self.existing()
        other = self.root / "other"
        other.mkdir()
        self.git(other, "init", "-b", "trunk")
        for location in ("项目管理", "../other/项目管理", "../主管办公室/私人区域/项目管理",
                         "../主管办公室", self.root.as_posix()):
            before = self.snapshot()
            self.office("adopt", "--management", location, "--apply", fail=True)
            self.assertEqual(before, self.snapshot())
        self.desk.parent.parent.write_bytes(b"private")
        before = self.snapshot()
        self.office("adopt", fail=True)
        self.office("adopt", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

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
        self.assertIn("候选", self.office("adopt", "--apply", fail=True))
        self.assertEqual(before, self.snapshot())

    def test_takeover_and_recovery_after_squash(self):
        base = self.existing()
        before = self.snapshot()
        self.office("adopt")
        self.assertEqual(before, self.snapshot())
        self.office("adopt", "--apply")
        self.assert_layout(TASK)
        self.assertIn("保留原规则", self.git(self.repo, "show", "HEAD:AGENTS.md"))
        self.assertEqual(self.git(self.repo, "rev-parse", "trunk"), base)
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 1)
        before = self.snapshot()
        self.office("adopt", "--apply")
        self.assertEqual(before, self.snapshot())
        self.git(self.repo, "switch", "trunk")
        self.git(self.repo, "merge", "--squash", TASK)
        self.save(self.repo, "integrate entry")
        self.git(self.repo, "branch", "chore/workspace-init", base)
        self.office("upgrade", "--apply")
        self.assert_layout()
        self.desk.rename(self.desk.with_suffix(".saved"))
        before = self.snapshot()
        self.office("upgrade", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_marker_alone_cannot_certify_navigation(self):
        self.office("new", "--apply")
        rules = self.repo / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().splitlines(keepends=True)[0] + b"# Custom\n")
        self.save(self.repo, "custom")
        before = self.snapshot()
        self.office("upgrade", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def token(self):
        preview = self.office("upgrade", "--migrate-board")
        return re.search(r"--confirm ([0-9a-f]+)", preview)[1]

    def migrate(self, token, **kwargs):
        return self.office("upgrade", "--migrate-board", "--confirm", token, "--apply", **kwargs)

    def test_migration_links_and_first_screen(self):
        self.old_station()
        self.board.write_bytes(("# 项目看板\n[回顶](#项目看板) [原表](项目看板.md#项目看板)\n"
                                "## 当前决定\n不发布\n" + "记录\n" * 100).encode())
        self.migrate(self.token())
        body = self.desk.read_text(encoding="utf-8")
        self.assertIn("## 主管速览", body.splitlines()[:6])
        for field in ("待拍板", "最近交付与证据", "当前重点", "下一步"):
            self.assertIn(field, body.split("## 当前决定")[0])
        self.assertEqual(body.count("#主管速览)"), 2)
        self.assertNotIn("#项目看板)", body)
        self.assertIn("不发布", body)

    def test_migration_checks_attachment_revision(self):
        self.old_station()
        evidence = self.board.with_name("证据.md")
        evidence.write_bytes("# 原因\n第一版".encode())
        self.board.write_bytes("[依据](证据.md#原因)".encode())
        first = self.token()
        evidence.write_bytes("# 原因\n第二版".encode())
        before = self.snapshot()
        self.migrate(first, fail=True)
        self.assertEqual(before, self.snapshot())
        self.assertNotEqual(first, self.token())
        evidence.write_bytes("# 已改名\n第二版".encode())
        self.assertIn("锚点", self.office("upgrade", "--migrate-board", fail=True))
        self.assertFalse(self.desk.exists())

    def test_migration_moves_existing_overview(self):
        self.old_station()
        self.board.write_bytes(("## 工作计划\n" + "历史\n" * 50 +
                                "## 主管速览\n等体验\n## 工作交接\n原地续做\n").encode())
        self.migrate(self.token())
        body = self.desk.read_text(encoding="utf-8")
        self.assertIn("等体验", body.splitlines()[:8])
        self.assertEqual(body.count("## 主管速览"), 1)
        self.assertEqual(body.count("历史"), 50)
        self.assertIn("原地续做", body)

    def test_migration_empty_handoff(self):
        self.old_station()
        self.board.write_bytes("## 工作交接\n".encode())
        before = self.snapshot()
        self.office("upgrade", "--migrate-board", fail=True)
        self.assertEqual(before, self.snapshot())

    def test_v04_migration_and_relative_attachment(self):
        self.existing()
        old = self.repo / BOARD
        old.parent.mkdir()
        old.write_bytes("# V0.4\r\n## 当前决定\r\n离线  \r\n[理由](../证据.md#原因)\r\n".encode())
        evidence = self.repo / "证据.md"
        evidence.write_bytes("# 原因\n网络不稳定\n".encode())
        source = self.save(self.repo, "old board")
        private = self.desk.parent.parent / "办公桌.md"
        private.parent.mkdir()
        private.write_bytes(b"\xffPRIVATE")
        before = self.snapshot()
        self.office("upgrade", "--apply", fail=True)
        token = self.token()
        self.migrate("wrong", fail=True)
        self.assertEqual(before, self.snapshot())
        self.migrate(token)
        self.assert_layout(TASK)
        self.assertEqual(private.read_bytes(), b"\xffPRIVATE")
        self.assertEqual(self.git(self.repo, "rev-parse", "trunk"), source)
        self.assertEqual(old.read_bytes(), (self.desk.parent / "迁移备份" / token / "现场.md").read_bytes())
        self.assertEqual(self.git(self.repo, "diff", "trunk", "--name-only"), "AGENTS.md")
        body = self.desk.read_text(encoding="utf-8")
        self.assertIn("离线  ", body)
        self.assertNotIn("PRIVATE", body)
        link = re.search(r"\[理由\]\((.*?)#原因\)", body)[1]
        self.assertEqual((self.desk.parent / unquote(link)).resolve(), evidence)
        self.desk.write_bytes(self.desk.read_bytes() + b"updated")
        before = self.snapshot()
        self.migrate(token)
        self.assertEqual(before, self.snapshot())

    def old_station(self):
        self.existing()
        self.git(self.repo, "worktree", "add", "--orphan", "-b", "office", self.station)
        self.board.parent.mkdir()
        self.board.write_bytes("## 当前决定\n日常离线\n".encode())
        return self.save(self.station, "old office")

    def test_early_v1_live_changes_and_interrupted_backup(self):
        tip = self.old_station()
        self.board.write_bytes(self.board.read_bytes() + b"T1 staged\n")
        self.git(self.station, "add", BOARD)
        stale = self.token()
        self.board.write_bytes(self.board.read_bytes() + b"T2 working\n")
        before = self.snapshot()
        self.migrate(stale, fail=True)
        self.assertEqual(before, self.snapshot())
        token = self.token()
        backup = self.desk.parent / "迁移备份" / token
        backup.mkdir(parents=True)
        staged = self.git(self.station, "show", ":" + BOARD)
        (backup / "现场.md").write_bytes(self.board.read_bytes())
        station = self.board.read_bytes()
        self.migrate(token)
        self.assert_layout(TASK)
        self.assertIn("T2 working", self.desk.read_text(encoding="utf-8"))
        self.assertEqual((backup / "暂存.md").read_text(encoding="utf-8").strip(), staged)
        self.assertEqual((backup / "提交.md").read_text(encoding="utf-8").strip(),
                         self.git(self.repo, "show", "office:" + BOARD))
        self.assertEqual(self.board.read_bytes(), station)
        self.assertEqual(self.git(self.station, "show", ":" + BOARD), staged)
        self.assertEqual(self.git(self.repo, "rev-parse", "office"), tip)
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 2)

    def test_branch_only_and_no_new_station(self):
        self.old_station()
        self.git(self.repo, "worktree", "remove", self.station)
        self.migrate(self.token())
        self.assertFalse(self.station.exists())
        self.assertIn("日常离线", self.desk.read_text(encoding="utf-8"))
        self.assertEqual(len(self.git(self.repo, "worktree", "list").splitlines()), 1)

    def test_conflicting_boards(self):
        self.old_station()
        old = self.repo / BOARD
        old.parent.mkdir()
        old.write_bytes(b"conflict")
        self.save(self.repo, "other")
        before = self.snapshot()
        self.office("upgrade", "--migrate-board", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())

    def interrupted(self, name):
        self.old_station()
        self.board.write_bytes("## 当前决定\n离线\n## 工作交接\n禁止发布，等体验\n".encode())
        token = self.token()
        # Fail during the last write, before a final path may be visible.
        probe = """
from pathlib import Path
import sys, runpy
script, repo, name, token = sys.argv[1:]
original = Path.open
class Partial:
    def __init__(self, stream):
        self.stream = stream
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.stream.close()
    def write(self, data):
        self.stream.write(data.split('禁止发布'.encode())[0])
        raise OSError('interrupted by fixture')
def cut(path, mode='r', *args, **kwargs):
    stream = original(path, mode, *args, **kwargs)
    return Partial(stream) if 'x' in mode and name in path.name else stream
Path.open = cut
sys.argv = [script, 'upgrade', repo, '--base', 'trunk', '--migrate-board',
            '--confirm', token, '--apply']
runpy.run_path(script, run_name='__main__')
"""
        result = self.cmd(sys.executable, "-c", probe, SCRIPT, self.repo, name, token, fail=True)
        self.assertIn("interrupted by fixture", result)
        self.assertFalse(self.desk.exists())
        self.assertIn("禁止发布", self.board.read_text(encoding="utf-8"))
        return token

    def test_interrupted_desk_publish(self):
        token = self.interrupted("办公桌.md")
        before = self.git(self.repo, "rev-parse", "HEAD")
        identity = re.search(r"V1\.1 id=([a-f0-9]+)", self.git(self.repo, "show", "HEAD:AGENTS.md"))[1]
        self.office("upgrade", "--migrate-board", "--confirm", token, "--resume", identity, "--apply")
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)
        self.assertIn("禁止发布", self.desk.read_text(encoding="utf-8"))
        self.assert_layout(TASK)

    def test_interrupted_backup_publish(self):
        token = self.interrupted("现场.md")
        path = self.desk.parent / "迁移备份" / token / "现场.md"
        self.assertFalse(path.exists())
        self.migrate(token)
        self.assertEqual(path.read_bytes(), self.board.read_bytes())

    def test_resume_detects_truncated_migration(self):
        self.old_station()
        self.board.write_bytes("## 工作交接\n只准测试，禁止发布\n".encode())
        token = self.token()
        self.migrate(token)
        data = self.desk.read_bytes()
        identity = re.search(rb"V1\.1 id=([a-f0-9]+)", data)[1].decode()
        # Even a nonempty last section can have lost a restriction.
        self.desk.write_bytes(data.replace("，禁止发布".encode(), b""))
        before = self.snapshot()
        self.office("upgrade", "--migrate-board", "--confirm", token, "--resume", identity,
                    "--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        self.desk.write_bytes(data.split("只准测试".encode())[0])
        self.office("upgrade", "--apply", fail=True)
        self.assertIn("禁止发布", self.board.read_text(encoding="utf-8"))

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
        identity = re.search(r"V1\.1 id=([a-f0-9]+)", self.git(self.repo, "show", "HEAD:AGENTS.md"))[1]
        self.office("adopt", "--apply", fail=True)
        before = self.snapshot()
        self.office("adopt", "--resume", identity, "--goal", "联网", "--apply", fail=True)
        self.assertEqual(before, self.snapshot())
        self.office("adopt", "--resume", identity, "--apply")
        self.assertIn("当前重点　仅限本地，禁止联网", self.desk.read_text(encoding="utf-8"))
        self.assert_layout(TASK)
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
        error = self.cmd(sys.executable, SCRIPT, "upgrade", second, "--base", "trunk",
                         "--apply", "--probe-management", fail=True)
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
